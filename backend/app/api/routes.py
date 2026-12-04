import asyncio
import json
import os
import tempfile
from pathlib import Path
from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse, Response
from starlette.background import BackgroundTask
from sqlalchemy import select
from app.config import config
from app.models import Job, Task, Session
from app.extractors import EXTRACTORS
from app.api.schemas import URLRequest, ScanRequest, JobRequest
from app.services.security import classify_url, expand_url, contained
from app.services.errors import friendly_error
from app.services.settings import Settings, get_settings, save_settings
from app.services.jobs import serialize_job, serialize_task, control_job, wake_dispatcher, update_job

router = APIRouter(prefix='/api')


def resolve_url(url: str):
    try:
        platform, kind, clean = expand_url(url)
        result = EXTRACTORS[platform].resolve(clean)
        return result | {'platform': platform, 'kind': result.get('kind', kind), 'source_url': clean}
    except Exception as exc:
        raise HTTPException(422, friendly_error(str(exc))) from None


@router.post('/resolve')
def resolve(body: URLRequest):
    return resolve_url(body.url)


def scan_channel(body: ScanRequest):
    try:
        platform, kind, url = expand_url(body.url)
        if platform == 'youtube' and kind == 'channel':
            from urllib.parse import urlsplit, urlunsplit
            p = urlsplit(url)
            parts = p.path.rstrip('/').split('/')
            # An explicit channel URL identifies the requested content even if
            # an older client sends the default tab='videos'.
            tab = body.tab
            if parts[-1] in {'videos', 'shorts', 'streams', 'live'}:
                tab = parts.pop()
                if tab == 'live': tab = 'streams'
            url = urlunsplit((p.scheme, p.netloc, '/'.join(parts) + '/' + tab, p.query, ''))
        start = (body.page - 1) * body.page_size + 1
        if start > body.filters.max_count:
            return {'items': [], 'page': body.page, 'has_more': False, 'unknown_fields': []}
        end = min(start + body.page_size - 1, body.filters.max_count)
        result = EXTRACTORS[platform].scan(url, start, end + 1)
        entries = result.get('entries') or ([result] if result.get('id') else [])
        more = len(entries) > end - start + 1 and end < body.filters.max_count
        items, unknown = [], set()
        for e in entries[:end - start + 1]:
            link = e.get('url') or e.get('webpage_url')
            if platform == 'youtube' and link and not link.startswith('http'): link = 'https://www.youtube.com/watch?v=' + link
            if not link: continue
            try: classify_url(link)
            except ValueError: continue
            date = (e.get('upload_date') or '').replace('-', '')
            duration, views = e.get('duration'), e.get('view_count')
            f = body.filters
            if f.date_from or f.date_to:
                if not date: unknown.add('upload_date'); continue
                if f.date_from and date < f.date_from.replace('-', ''): continue
                if f.date_to and date > f.date_to.replace('-', ''): continue
            if f.min_duration or f.max_duration:
                if duration is None: unknown.add('duration'); continue
                if duration < f.min_duration or (f.max_duration and duration > f.max_duration): continue
            if f.min_views:
                if views is None: unknown.add('view_count'); continue
                if views < f.min_views: continue
            items.append(e | {'url': link, 'platform': platform})
        return {'title': result.get('title'), 'items': items, 'page': body.page, 'has_more': more, 'unknown_fields': sorted(unknown), 'scanned': len(entries)}
    except Exception as exc:
        raise HTTPException(422, friendly_error(str(exc))) from None


@router.post('/channel/scan')
def scan(body: ScanRequest):
    return scan_channel(body)


@router.post('/jobs', status_code=201)
def create_job(body: JobRequest):
    urls = body.urls + [i.url for i in body.items]
    if body.channel:
        channel = body.channel.model_copy(deep=True)
        channel.page = 1
        while True:
            result = scan_channel(channel)
            urls += [i['url'] for i in result['items']]
            if not result['has_more'] or len(urls) >= config.max_batch: break
            channel.page += 1
    urls = list(dict.fromkeys(urls))
    if body.channel and not urls:
        raise HTTPException(422, 'Không tìm thấy video phù hợp. Thử đổi bộ lọc hoặc cookies. / No matching videos. Try different filters or cookies.')
    if not urls or len(urls) > config.max_batch:
        raise HTTPException(422, f'Cần từ 1 đến {config.max_batch} URL / Invalid URL count')
    normalized = []
    for url in urls:
        try: platform, kind, clean = classify_url(url.strip())
        except ValueError as exc: raise HTTPException(422, str(exc)) from None
        if kind in {'channel', 'playlist'}:
            raise HTTPException(422, 'Hãy quét kênh/playlist và chọn video trước / Scan and select videos first')
        normalized.append((platform, clean))
    with Session() as db:
        job = Job(name=body.name, options=body.options.model_dump() | {'_download_dir': get_settings().download_dir})
        job.tasks = [Task(url=url, platform=platform) for platform, url in normalized]
        db.add(job)
        db.commit()
        result = serialize_job(job)
    wake_dispatcher()
    return result


@router.get('/jobs')
def list_jobs(q: str = '', platform: str = '', status: str = '', page: int = Query(1, ge=1), page_size: int = Query(30, ge=1, le=100)):
    with Session() as db:
        statement = select(Job)
        if q:
            statement = statement.where(Job.name.contains(q) | Job.tasks.any(Task.title.contains(q)) | Job.tasks.any(Task.url.contains(q)))
        if platform: statement = statement.where(Job.tasks.any(Task.platform == platform))
        if status == 'history': statement = statement.where(Job.status.in_(['completed', 'failed', 'cancelled']))
        elif status: statement = statement.where(Job.status == status)
        rows = db.scalars(statement.order_by(Job.created_at.desc()).offset((page - 1) * page_size).limit(page_size + 1)).all()
        return {'items': [serialize_job(j) for j in rows[:page_size]], 'has_more': len(rows) > page_size, 'page': page}


@router.get('/auto-downloads')
def automatic_download_requests():
    with Session() as db:
        jobs = db.scalars(select(Job).where(
            Job.status.in_(['completed', 'failed']),
            Job.options['_auto_zip_request'].as_string().is_not(None),
        ).order_by(Job.created_at.desc())).all()
        return {'items': [serialize_job(job) for job in jobs]}


@router.get('/jobs/{job_id}')
def job_detail(job_id: str):
    with Session() as db:
        job = db.get(Job, job_id)
        if not job: raise HTTPException(404, 'Job not found')
        return serialize_job(job)


@router.post('/jobs/{job_id}/{action}')
def job_action(job_id: str, action: str):
    if action == 'auto-save':
        with Session() as db:
            job = db.get(Job, job_id)
            if not job: raise HTTPException(404, 'Job not found')
            if job.status not in {'completed', 'failed'} or not any(t.status == 'completed' and t.files for t in job.tasks):
                raise HTTPException(409, 'Chưa có file để tự lưu / No completed files to save')
            from uuid import uuid4
            job.options = job.options | {'zip': True, '_auto_zip_request': str(uuid4())}
            db.commit()
            return serialize_job(job)
    if action not in {'pause', 'resume', 'cancel', 'retry'}: raise HTTPException(404)
    try: return control_job(job_id, action)
    except LookupError: raise HTTPException(404, 'Job not found') from None
    except ValueError as exc: raise HTTPException(409, str(exc)) from None


@router.post('/tasks/{task_id}/{action}')
def task_action(task_id: str, action: str):
    if action not in {'pause', 'resume', 'cancel', 'retry'}: raise HTTPException(404)
    with Session() as db:
        task = db.get(Task, task_id)
        if not task: raise HTTPException(404)
        allowed = {'pause': {'queued', 'scheduled', 'downloading'}, 'resume': {'paused'}, 'cancel': {'queued', 'scheduled', 'downloading', 'paused'}, 'retry': {'failed'}}
        if task.status not in allowed[action]: raise HTTPException(409, 'Thao tác không phù hợp với trạng thái hiện tại')
        if task.job.status in {'paused', 'cancelled'} and action in {'retry', 'resume'}: raise HTTPException(409, 'Hãy tiếp tục job trước / Resume the job first')
        task.control_version += 1
        task.status = {'pause': 'paused', 'resume': 'queued', 'cancel': 'cancelled', 'retry': 'queued'}[action]
        if action == 'retry':
            task.attempts, task.error = 0, None
            from app.services.bundles import bundle_path
            bundle_path(task.job_id).unlink(missing_ok=True)
        update_job(db, task.job)
        db.commit()
        result = serialize_task(task)
    wake_dispatcher()
    return result


@router.get('/jobs/{job_id}/events')
async def events(job_id: str, request: Request):
    job_detail(job_id)
    async def stream():
        previous = None
        while not await request.is_disconnected():
            data = await asyncio.to_thread(job_detail, job_id)
            encoded = json.dumps(data, ensure_ascii=False)
            if encoded != previous:
                yield f'event: progress\ndata: {encoded}\n\n'
                previous = encoded
            else: yield ': heartbeat\n\n'
            await asyncio.sleep(1)
    return StreamingResponse(stream(), media_type='text/event-stream', headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})


@router.get('/files/{task_id}')
def download_file(task_id: str, index: int = Query(0, ge=0)):
    with Session() as db:
        task = db.get(Task, task_id)
        if not task or task.status != 'completed' or index >= len(task.files): raise HTTPException(404, 'File not found')
        try: path = contained(config.data_dir, task.files[index])
        except ValueError: raise HTTPException(403) from None
        if not path.is_file(): raise HTTPException(410, 'File expired')
        return FileResponse(path, filename=path.name)


@router.head('/jobs/{job_id}/zip')
def zip_metadata(job_id: str):
    with Session() as db:
        job = db.get(Job, job_id)
        if not job: raise HTTPException(404)
        if any(t.status in {'queued', 'scheduled', 'downloading', 'paused'} for t in job.tasks): raise HTTPException(409)
        from app.services.bundles import bundle_entries, bundle_path, cached_bundle_name
        if not bundle_entries(job): raise HTTPException(404)
        cached = bundle_path(job_id)
        name = cached_bundle_name(cached)
        if name: return FileResponse(cached, filename=name)
        return Response(status_code=204)


@router.get('/jobs/{job_id}/zip')
def download_zip(job_id: str):
    with Session() as db:
        job = db.get(Job, job_id)
        if not job: raise HTTPException(404)
        if any(t.status in {'queued', 'scheduled', 'downloading', 'paused'} for t in job.tasks): raise HTTPException(409, 'Hãy đợi job hoàn tất / Wait until job finishes')
        from app.services.bundles import bundle_entries, bundle_path, cached_bundle_name, write_bundle
        entries = bundle_entries(job)
        if not entries: raise HTTPException(404, 'Không có file / No files')
        cached = bundle_path(job_id)
        cached_name = cached_bundle_name(cached)
        if cached_name: return FileResponse(cached, filename=cached_name)
        fd, name = tempfile.mkstemp(suffix='.zip', dir=config.data_dir)
        os.close(fd)
        try:
            filename = write_bundle(name, entries)
        except Exception:
            Path(name).unlink(missing_ok=True)
            raise
        return FileResponse(name, filename=filename, background=BackgroundTask(Path(name).unlink, missing_ok=True))


@router.get('/settings')
def read_settings():
    settings = get_settings().model_dump()
    # Never return proxy credentials to the browser.
    proxy = settings.pop('proxy')
    cookies = {p: (config.data_dir / 'cookies' / f'{p}.txt').exists() for p in EXTRACTORS}
    import importlib.metadata
    return settings | {'proxy_configured': bool(proxy), 'cookies': cookies, 'yt_dlp_version': engine_version()}


def engine_version():
    from app.services.engine import process
    # Distribution installed in shared target is detected independently of imported code.
    current = config.data_dir / 'engine/current'
    if current.exists():
        for metadata in current.glob('yt_dlp-*.dist-info'):
            return metadata.name.removeprefix('yt_dlp-').removesuffix('.dist-info')
    import importlib.metadata
    return importlib.metadata.version('yt-dlp')


@router.put('/settings')
def put_settings(body: dict):
    existing = get_settings().model_dump()
    allowed = set(Settings.model_fields)
    if set(body) - allowed: raise HTTPException(422, 'Unknown setting')
    try: settings = Settings(**(existing | body))
    except ValueError: raise HTTPException(422, 'Cấu hình không hợp lệ / Invalid settings') from None
    save_settings(settings)
    return read_settings()


@router.post('/cookies/{platform}')
async def upload_cookies(platform: str, file: UploadFile = File(...)):
    if platform not in EXTRACTORS: raise HTTPException(404)
    content = await file.read(1024 * 1024 + 1)
    if len(content) > 1024 * 1024: raise HTTPException(413, 'Tối đa 1 MB')
    try:
        text = content.decode('utf-8')
        if not text.startswith(('# Netscape HTTP Cookie File', '# HTTP Cookie File')): raise ValueError()
        from app.services.security import HOSTS
        for line in text.splitlines():
            if not line or (line.startswith('#') and not line.startswith('#HttpOnly_')): continue
            fields = line.removeprefix('#HttpOnly_').split('\t')
            if len(fields) != 7 or not fields[4].isdigit(): raise ValueError()
            domain = fields[0].lstrip('.')
            if not any(domain == host or host.endswith('.' + domain) for host in HOSTS[platform]): raise ValueError()
    except (UnicodeDecodeError, ValueError): raise HTTPException(422, 'Cookies Netscape không hợp lệ hoặc sai nền tảng / Invalid cookie file or domain') from None
    root = config.data_dir / 'cookies'
    root.mkdir(mode=0o700, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=root)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, 'wb') as handle: handle.write(content)
        os.replace(tmp, root / f'{platform}.txt')
    finally: Path(tmp).unlink(missing_ok=True)
    return {'ok': True}


@router.delete('/cookies/{platform}')
def delete_cookies(platform: str):
    if platform not in EXTRACTORS: raise HTTPException(404)
    (config.data_dir / 'cookies' / f'{platform}.txt').unlink(missing_ok=True)
    return {'ok': True}


@router.post('/engine/update', status_code=202)
def update_engine():
    from app.workers.maintenance import update_engine_task
    try:
        result = update_engine_task.apply_async(retry=False)
    except Exception: raise HTTPException(503, 'Worker unavailable') from None
    return {'task_id': result.id}


@router.get('/engine/update/{task_id}')
def engine_update_status(task_id: str):
    from app.workers.celery_app import celery
    result = celery.AsyncResult(task_id)
    return {'state': result.state, 'version': result.result if result.successful() else None}
