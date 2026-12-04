"""Fresh process per operation so a shared yt-dlp update takes effect immediately."""
import json
import re
import sys
from pathlib import Path
from app.config import config

runtime = config.data_dir / 'engine/current'
if runtime.exists():
    sys.path.insert(0, str(runtime.resolve()))
# Guard the actual socket destination, including CDN redirects and DNS rebinding.
# Only the runner performs external networking; it never needs private network access.
import socket
import ipaddress
_socket_connect = socket.socket.connect

def public_connect(sock, address):
    if sock.family in (socket.AF_INET, socket.AF_INET6):
        if not ipaddress.ip_address(address[0]).is_global:
            raise OSError('Private destination blocked')
    return _socket_connect(sock, address)

socket.socket.connect = public_connect
import yt_dlp
from yt_dlp.postprocessor import PostProcessor
from app.services.transcripts import transcript_language, transcript_text
from app.services.security import classify_url, expand_url, output_template, contained
from app.services.settings import get_settings
from app.extractors.douyin_fallback import extract_douyin


class QuietLogger:
    def debug(self, msg): pass
    def warning(self, msg): pass
    def error(self, msg): pass


class SessionYoutubeDL(yt_dlp.YoutubeDL):
    def save_cookies(self):
        # Use the uploaded jar for this process; never overwrite a newer upload.
        pass


class TranscriptPP(PostProcessor):
    def run(self, info):
        for sub in (info.get('requested_subtitles') or {}).values():
            path = Path(sub.get('filepath', ''))
            if path.suffix != '.srt' or not path.is_file():
                continue
            text = transcript_text(path.read_text(encoding='utf-8-sig'))
            if text:
                target = path.with_suffix('.txt')
                target.write_text(text, encoding='utf-8')
                destination = info['__files_to_move'].get(str(path), str(path))
                info['__files_to_move'][str(target)] = str(Path(destination).with_suffix('.txt'))
        return [], info


def emit(value):
    print(json.dumps(value, ensure_ascii=False), flush=True)


def metadata(info: dict) -> dict:
    thumb = info.get('thumbnail') or next((t.get('url') for t in reversed(info.get('thumbnails') or []) if t.get('url')), None)
    return {key: info.get(key) for key in ('id', 'title', 'duration', 'uploader', 'upload_date', 'view_count', 'webpage_url')} | {'url': info.get('webpage_url') or info.get('url'), 'thumbnail': thumb, 'formats': sorted({f.get('height') for f in info.get('formats', []) if f.get('height') and f.get('vcodec') != 'none'}, reverse=True)}


def main(payload: dict):
    settings = get_settings()
    platform, kind, url = expand_url(payload['url'])
    if platform == 'tiktok' and '/photo/' in url:
        raise ValueError('TikTok slideshow unsupported')
    cookies = config.data_dir / 'cookies' / f'{platform}.txt'
    opts = {'quiet': True, 'no_warnings': True, 'logger': QuietLogger(), 'socket_timeout': 25, 'retries': 2, 'fragment_retries': 2, 'noplaylist': True, 'js_runtimes': {'node': {}}, 'proxy': settings.proxy or None, 'cachedir': False, 'restrictfilenames': False, 'windowsfilenames': True}
    if cookies.exists():
        # SessionYoutubeDL reads this jar without persisting session mutations.
        opts['cookiefile'] = str(cookies)
    if payload['action'] == 'extract':
        if payload.get('flat'):
            opts.update(extract_flat='in_playlist', noplaylist=False, playliststart=payload['start'], playlistend=payload['end'], lazy_playlist=True)
        with SessionYoutubeDL(opts) as ydl:
            try:
                info = ydl.extract_info(url, download=False)
            except Exception:
                if platform != 'douyin' or payload.get('flat'):
                    raise
                info = extract_douyin(ydl, url)
            if info.get('entries') is not None:
                entries = [metadata(entry) for entry in info['entries'] if entry]
                emit({'platform': platform, 'kind': 'playlist' if kind == 'video' else kind, 'title': info.get('title'), 'entries': entries})
            else:
                emit(metadata(info) | {'platform': platform, 'kind': kind})
        return
    if platform == 'bilibili':
        opts['noplaylist'] = False
        # Bilibili's CDN can reject full-file requests with 403 while accepting
        # byte ranges. Let yt-dlp download and resume media in bounded chunks.
        opts['http_chunk_size'] = 10 * 1024 * 1024
    task_id = payload['task_id']
    options = payload['options']
    root = contained(config.data_dir, options.get('_download_dir', settings.download_dir)) / payload['job_id'] / task_id
    root.mkdir(parents=True, exist_ok=True)
    opts.update({'max_filesize': settings.max_file_mb * 1024 * 1024 or None, 'ratelimit': settings.rate_limit_kbps * 1024 or None})
    if platform == 'youtube':
        opts.update(sleep_interval_requests=0.75, sleep_interval_subtitles=5)
    quality, fmt = options.get('quality', 'best'), options.get('format', 'mp4')
    if fmt in {'mp3', 'm4a'}:
        opts.update(format='bestaudio/best', postprocessors=[{'key': 'FFmpegExtractAudio', 'preferredcodec': fmt}])
    else:
        cap = '' if quality == 'best' else f'[height<={int(quality)}]'
        opts.update(format=f'bv*{cap}+ba/b{cap}', merge_output_format=fmt,
                    postprocessors=[{'key': 'FFmpegVideoRemuxer', 'preferedformat': fmt}])
    transcript = options.get('transcript', True)
    captions = options.get('subtitles', False) or transcript
    opts.update(writesubtitles=captions, writeautomaticsub=captions, subtitleslangs=['vi', 'en', 'zh.*'], writethumbnail=options.get('thumbnail', True), continuedl=True)
    if transcript:
        opts['subtitlesformat'] = 'srt/vtt/best'
        opts['postprocessors'].append({'key': 'FFmpegSubtitlesConvertor', 'format': 'srt'})
    progress_counter = [0]

    def hook(data):
        if data.get('status') in {'downloading', 'finished'}:
            total = data.get('total_bytes') or data.get('total_bytes_estimate') or 0
            downloaded = data.get('downloaded_bytes') or 0
            if settings.max_file_mb and downloaded > settings.max_file_mb * 1024 * 1024:
                raise ValueError('SIZE_LIMIT')
            import time
            if time.monotonic() - progress_counter[0] >= 0.5 or data.get('status') == 'finished':
                emit({'event': 'progress', 'progress': min(99, downloaded / total * 100) if total else 0, 'speed': data.get('speed') or 0, 'eta': data.get('eta') or 0})
                progress_counter[0] = time.monotonic()
    opts['progress_hooks'] = [hook]
    pending_markers = []
    skip_count = 0
    with SessionYoutubeDL(opts) as ydl:
        if transcript:
            ydl.add_post_processor(TranscriptPP(ydl))
        try:
            info = ydl.extract_info(url, download=False)
        except Exception:
            if platform != 'douyin': raise
            info = extract_douyin(ydl, url)
        if info.get('entries') is not None:
            entries = [i for i in info['entries'] if i]
            part = options.get('part', 1)
            if part == 'all':
                selected = entries
            else:
                if int(part) > len(entries): raise ValueError('Invalid part')
                selected = [entries[int(part) - 1]]
        else:
            selected = [info]
        for item in selected:
            if item.get('_type') in {'url', 'url_transparent'}:
                _, _, child_url = expand_url(item['url'])
                item = ydl.extract_info(child_url, download=False)
            if transcript:
                language = transcript_language(item)
                if language is None and platform != 'bilibili':
                    skip_count += 1
                    continue
                # Bilibili videos often have burned-in captions only. Still save
                # the video, and never reuse the preceding part's subtitle language.
                ydl.params['subtitleslangs'] = [re.escape(language)] if language else []
                ydl.params['writesubtitles'] = language is not None
                ydl.params['writeautomaticsub'] = language is not None
            if item.get('is_live') or (settings.max_duration and (item.get('duration') or 0) > settings.max_duration):
                raise ValueError('DURATION_LIMIT')
            archive_key = f'{platform} {item["id"]}'
            archive = config.data_dir / 'archive'
            archive.mkdir(exist_ok=True)
            marker = archive / (platform + '_' + __import__('hashlib').sha256(archive_key.encode()).hexdigest())
            import fcntl
            archive_lock = open(str(marker) + '.lock', 'a')
            fcntl.flock(archive_lock, fcntl.LOCK_EX)
            if options.get('skip_downloaded', True) and marker.exists():
                archive_lock.close()
                skip_count += 1
                continue
            ydl.params['outtmpl'] = {'default': str(root / output_template(settings.filename_template, item, platform))}
            if settings.max_file_mb and (item.get('filesize') or item.get('filesize_approx') or 0) > settings.max_file_mb * 1024 * 1024:
                raise ValueError('SIZE_LIMIT')
            emit({'event': 'metadata', 'title': item.get('title', ''), 'thumbnail': item.get('thumbnail')})
            ydl.process_ie_result(item, download=True)
            pending_markers.append((marker, archive_lock))
            emit({'event': 'metadata', 'title': item.get('title', ''), 'thumbnail': item.get('thumbnail')})
    files = [str(p.relative_to(config.data_dir)) for p in root.rglob('*') if p.is_file() and p.suffix not in {'.part', '.ytdl'}]
    if skip_count == len(selected):
        emit({'event': 'complete', 'files': [], 'skipped': True})
        return
    if not any(Path(f).suffix.lower() in {'.mp4', '.mkv', '.mp3', '.m4a', '.webm', '.opus', '.ogg', '.flv', '.mov', '.avi'} for f in files):
        raise ValueError('SIZE_LIMIT or no downloadable media')
    if settings.max_file_mb and sum((config.data_dir / f).stat().st_size for f in files) > settings.max_file_mb * 1024 * 1024:
        for file in files: (config.data_dir / file).unlink(missing_ok=True)
        raise ValueError('SIZE_LIMIT')
    import subprocess
    for relative in files:
        path = config.data_dir / relative
        if settings.max_duration and path.suffix.lower() in {'.mp4', '.mkv', '.mp3', '.m4a', '.webm', '.opus', '.ogg', '.flv', '.mov', '.avi'}:
            probe = subprocess.run(['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration', '-of', 'json', str(path)], capture_output=True, text=True, timeout=30)
            duration = float(json.loads(probe.stdout or '{}').get('format', {}).get('duration', 0))
            if duration > settings.max_duration:
                for file in files: (config.data_dir / file).unlink(missing_ok=True)
                raise ValueError('DURATION_LIMIT')
    for marker, archive_lock in pending_markers:
        marker.touch(mode=0o600)
        archive_lock.close()
    emit({'event': 'complete', 'files': files, 'skipped': not files})


if __name__ == '__main__':
    payload = {}
    try:
        payload = json.loads(sys.stdin.readline())
        main(payload)
    except Exception as exc:
        # Parent maps this to a safe friendly error. No raw exception is persisted or logged.
        from app.services.errors import friendly_error, retryable
        platform, cookies_available = None, None
        try:
            platform, _, _ = classify_url(payload['url'])
            cookies_available = (config.data_dir / 'cookies' / f'{platform}.txt').is_file()
        except (KeyError, TypeError, ValueError):
            pass
        emit({'error': friendly_error(str(exc), platform=platform, cookies_available=cookies_available), 'retryable': retryable(str(exc))})
        sys.exit(1)
