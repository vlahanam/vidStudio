import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.models import Base, engine, Session, Job, Task
from app.api import routes
from app.services import jobs
from app.api.schemas import ScanRequest


class Pipeline:
    def incr(self, *_): return self
    def expire(self, *_): return self
    async def execute(self): return [1, True]
    async def __aenter__(self): return self
    async def __aexit__(self, *_): pass


@pytest.fixture
def client(monkeypatch):
    from conftest import TEMP
    # Refuse schema resets unless the test-only database was configured.
    assert engine.url.database == str(Path(TEMP.name) / 'test.db')
    import app.main as main
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    monkeypatch.setattr(main.rate_cache, 'pipeline', lambda **_: Pipeline())
    monkeypatch.setattr(routes, 'wake_dispatcher', lambda: None)
    monkeypatch.setattr(jobs, 'wake_dispatcher', lambda: None)
    with TestClient(app) as c: yield c


def test_job_lifecycle(client):
    response = client.post('/api/jobs', json={'urls': ['https://youtu.be/a', 'https://youtu.be/b', 'https://youtu.be/a']})
    assert response.status_code == 201
    data = response.json()
    assert data['total'] == 2
    id = data['id']
    assert client.post(f'/api/jobs/{id}/pause').json()['status'] == 'paused'
    assert all(t['status'] == 'paused' for t in client.get(f'/api/jobs/{id}').json()['tasks'])
    assert client.post(f'/api/jobs/{id}/resume').json()['status'] == 'queued'
    task = data['tasks'][0]['id']
    assert client.post(f'/api/tasks/{task}/cancel').json()['status'] == 'cancelled'
    assert client.post(f'/api/jobs/{id}/cancel').json()['status'] == 'cancelled'
    assert client.get('/api/jobs?status=history&platform=youtube').json()['items'][0]['id'] == id
    assert client.get(f'/api/jobs/{id}/zip').status_code == 404
    assert client.get(f'/api/files/{task}').status_code == 404


def test_invalid_batch_is_atomic(client):
    assert client.post('/api/jobs', json={'urls': ['https://youtu.be/a', 'https://localhost/secret']}).status_code == 422
    assert client.get('/api/jobs').json()['items'] == []
    assert client.post('/api/jobs', json={'urls': ['https://youtube.com/@abc']}).status_code == 422


def test_request_automatic_save_for_completed_job(client):
    data = client.post('/api/jobs', json={'urls': ['https://www.bilibili.com/video/BV17gyWzfEoD/']}).json()
    path = f'/api/jobs/{data["id"]}/auto-save'
    assert client.post(path).status_code == 409
    with Session() as db:
        task = db.get(Task, data['tasks'][0]['id'])
        task.status, task.files = 'completed', ['downloads/test.mp4']
        task.job.status = 'completed'
        db.commit()
    first = client.post(path).json()
    assert first['status'] == 'completed'
    assert first['options']['zip'] is True
    assert first['options']['_auto_zip_request']
    assert client.get('/api/auto-downloads').json()['items'][0]['id'] == data['id']
    second = client.post(path).json()
    assert second['options']['_auto_zip_request'] != first['options']['_auto_zip_request']


def test_retry_failed_task(client):
    data = client.post('/api/jobs', json={'urls': ['https://youtu.be/a']}).json()
    with Session() as db:
        t = db.get(Task, data['tasks'][0]['id'])
        t.status, t.error, t.attempts = 'failed', 'Network failure', 4
        t.job.status = 'failed'
        db.commit()
    result = client.post(f'/api/jobs/{data["id"]}/retry').json()
    assert result['tasks'][0]['status'] == 'queued'
    assert result['tasks'][0]['attempts'] == 0


def test_scan_filters_and_pagination(client, monkeypatch):
    monkeypatch.setattr(routes, 'expand_url', lambda _: ('youtube', 'channel', 'https://youtube.com/@abc'))
    monkeypatch.setattr(routes.EXTRACTORS['youtube'], 'scan', lambda *args: {'entries': [
        {'id': 'a', 'url': 'https://youtu.be/a', 'upload_date': '20260301', 'duration': 100, 'view_count': 1000},
        {'id': 'b', 'url': 'https://youtu.be/b', 'upload_date': None, 'duration': None},
        {'id': 'c', 'url': 'https://youtu.be/c', 'upload_date': '20200101', 'duration': 100},
    ]})
    result = client.post('/api/channel/scan', json={'url': 'https://youtube.com/@abc', 'page_size': 2, 'filters': {'max_count': 5, 'date_from': '2026-01-01'}}).json()
    assert len(result['items']) == 1 and result['has_more']
    assert 'upload_date' in result['unknown_fields']


def test_cookie_security(client):
    assert client.post('/api/cookies/youtube', files={'file': ('cookies.txt', b'secret')}).status_code == 422
    malicious = b'# Netscape HTTP Cookie File\n.evil.com\tTRUE\t/\tTRUE\t2000000000\tsid\tsecret\n'
    assert client.post('/api/cookies/youtube', files={'file': ('cookies.txt', malicious)}).status_code == 422
    valid = malicious.replace(b'.evil.com', b'.youtube.com')
    assert client.post('/api/cookies/youtube', files={'file': ('cookies.txt', valid)}).status_code == 200
    result = client.get('/api/settings')
    assert result.json()['cookies']['youtube']
    assert 'secret' not in result.text
    assert client.delete('/api/cookies/youtube').status_code == 200


def test_settings_and_path_traversal(client):
    assert client.put('/api/settings', json={'download_dir': '../cookies'}).status_code == 422
    assert client.put('/api/settings', json={'filename_template': '../{id}.{ext}'}).status_code == 422
    assert client.put('/api/settings', json={'concurrency': 3, 'proxy': 'http://user:secret@proxy.example:8080'}).status_code == 200
    assert 'secret' not in client.get('/api/settings').text


def test_mock_download_and_zip(client, monkeypatch):
    from app.workers import tasks
    from app.config import config
    import subprocess
    import sys
    class Lock:
        def acquire(self, **_): return True
        def release(self): pass
        def extend(self, *_args, **_kwargs): pass
    monkeypatch.setattr(tasks.cache, 'lock', lambda *args, **kwargs: Lock())
    data = client.post('/api/jobs', json={'urls': ['https://youtu.be/a']}).json()
    relative = f'downloads/{data["id"]}/{data["tasks"][0]["id"]}/video.mp4'
    target = config.data_dir / relative
    target.parent.mkdir(parents=True)
    target.write_bytes(b'mock-video-data')
    def mocked_engine(payload):
        return subprocess.Popen([sys.executable, '-c', 'import json; print(json.dumps(' + repr({'event': 'complete', 'files': [relative], 'skipped': False}) + '))'], stdout=subprocess.PIPE, text=True, start_new_session=True)
    monkeypatch.setattr(tasks, 'process', mocked_engine)
    tasks.download.run(data['tasks'][0]['id'])
    result = client.get('/api/jobs/' + data['id']).json()
    assert result['status'] == 'completed'
    assert result['progress'] == 100
    assert client.get('/api/files/' + data['tasks'][0]['id']).content == b'mock-video-data'
    archive = client.get('/api/jobs/' + data['id'] + '/zip')
    assert archive.status_code == 200 and archive.content.startswith(b'PK')


def test_zip_timestamp_slug_layout_and_legacy_cache(client, monkeypatch):
    import io
    import zipfile
    from app.config import config
    from app.services import bundles
    monkeypatch.setattr(bundles, 'bundle_stamp', lambda: '1024241242026')
    job = client.post('/api/jobs', json={'urls': ['https://youtu.be/a', 'https://youtu.be/b']}).json()
    with Session() as db:
        for entry in job['tasks']:
            task = db.get(Task, entry['id'])
            task.title, task.status = 'Yêu một lần đau', 'completed'
            task.files = []
            for filename in ('clip.mp4', 'clip.jpg', 'clip.vi.txt'):
                relative = f'downloads/{job["id"]}/{task.id}/youtube/uploader/{filename}'
                file = config.data_dir / relative
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(filename.encode())
                task.files = task.files + [relative]
        db.get(Job, job['id']).status = 'completed'
        db.commit()
    # An archive cached by the old layout must not be returned unchanged.
    old = bundles.bundle_path(job['id'])
    old.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(old, 'w') as archive:
        archive.comment = b'vidstudio-slug-v1:1024241242026'
        archive.writestr('old-layout.mp4', b'old')
    uncached = client.head(f'/api/jobs/{job["id"]}/zip')
    assert uncached.status_code == 204 and uncached.content == b''
    response = client.get(f'/api/jobs/{job["id"]}/zip')
    assert response.headers['content-disposition'] == 'attachment; filename="1024241242026.zip"'
    expected = {f'1024241242026/{folder}/{name}' for folder in ('Yeu-mot-lan-dau', 'Yeu-mot-lan-dau-2') for name in ('clip.mp4', 'clip.jpg', 'clip.vi.txt')}
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert set(archive.namelist()) == expected
    bundles.build_bundle(job['id'])
    cached = client.get(f'/api/jobs/{job["id"]}/zip')
    metadata = client.head(f'/api/jobs/{job["id"]}/zip')
    assert metadata.status_code == 200 and metadata.content == b''
    for header in ('content-length', 'etag', 'content-disposition'):
        assert metadata.headers[header] == cached.headers[header]
    assert cached.headers['content-disposition'] == response.headers['content-disposition']
    with zipfile.ZipFile(io.BytesIO(cached.content)) as archive:
        assert set(archive.namelist()) == expected


def test_zip_long_korean_names_are_compatible_with_windows(tmp_path):
    import unicodedata
    import zipfile
    from types import SimpleNamespace
    from app.config import config
    from app.services import bundles

    # NFKD used to expand Korean syllables into multiple characters, producing
    # ZIP paths longer than Explorer can read even though their CRCs are valid.
    title = '리정 미모의 축복은 끝이 없는 챌린지 ' * 5
    filenames = ['리정미모축복' * 10 + ending for ending in ('a.ko-orig.txt', 'b.ko-orig.txt')]
    tasks = []
    for index in range(2):
        files = []
        for filename in filenames:
            path = config.data_dir / str(index) / filename
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b'video-content')
            files.append(str(path.relative_to(config.data_dir)))
        tasks.append(SimpleNamespace(title=title, status='completed', files=files))
    entries = bundles.bundle_entries(SimpleNamespace(tasks=tasks))
    target = tmp_path / 'windows.zip'
    bundles.write_bundle(target, entries)
    with zipfile.ZipFile(target) as archive:
        names = archive.namelist()
        assert len(names) == len(set(names)) == 4
        assert all(len(name.encode('utf-8')) < 240 for name in names)
        assert all(unicodedata.is_normalized('NFC', name) for name in names)
        assert all(name.endswith('.txt') for name in names)
        assert all(archive.read(name) == b'video-content' for name in names)


def test_auth_and_csrf(client, monkeypatch):
    from app.config import config
    monkeypatch.setattr(config, 'api_token', 'test-token')
    assert client.get('/api/jobs').status_code == 401
    assert client.get('/api/jobs', headers={'Authorization': 'Bearer test-token'}).status_code == 200
    assert client.post('/api/jobs', json={'urls': ['https://youtu.be/a']}, headers={'Authorization': 'Bearer test-token', 'Origin': 'https://evil.example'}).status_code == 403
    assert client.get('/docs').status_code == 200
    assert client.get('/api/health').status_code == 200


def test_live_worker_pause_stops_process(client, monkeypatch):
    import subprocess
    import sys
    import threading
    from app.workers import tasks
    class Lock:
        def acquire(self, **_): return True
        def release(self): pass
        def extend(self, *_args, **_kwargs): pass
    monkeypatch.setattr(tasks.cache, 'lock', lambda *args, **kwargs: Lock())
    started = threading.Event()
    processes = []
    def mocked_engine(payload):
        proc = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'], stdout=subprocess.PIPE, text=True, start_new_session=True)
        processes.append(proc)
        started.set()
        return proc
    monkeypatch.setattr(tasks, 'process', mocked_engine)
    job = client.post('/api/jobs', json={'urls': ['https://youtu.be/a']}).json()
    thread = threading.Thread(target=tasks.download.run, args=(job['tasks'][0]['id'],))
    thread.start()
    assert started.wait(5)
    assert client.post(f'/api/jobs/{job["id"]}/pause').status_code == 200
    thread.join(5)
    assert not thread.is_alive()
    assert processes[0].poll() is not None
    assert client.get('/api/jobs/' + job['id']).json()['tasks'][0]['status'] == 'paused'


def test_auto_zip_and_retention_cleanup(client, monkeypatch):
    from app.workers import tasks
    from app.config import config
    from app.services.bundles import build_bundle, bundle_path
    job = client.post('/api/jobs', json={'urls': ['https://youtu.be/a'], 'options': {'zip': True}}).json()
    task_id = job['tasks'][0]['id']
    relative = f'downloads/{job["id"]}/{task_id}/test.mp4'
    file = config.data_dir / relative
    file.parent.mkdir(parents=True)
    file.write_bytes(b'video')
    partial = file.parent / 'leftover.part'
    partial.write_bytes(b'incomplete')
    with Session() as db:
        t = db.get(Task, task_id)
        t.status, t.files, t.updated_at = 'completed', [relative], '2000-01-01T00:00:00+00:00'
        t.job.status = 'completed'
        db.commit()
    assert build_bundle(job['id']).is_file()
    assert client.get('/api/jobs/' + job['id'] + '/zip').content.startswith(b'PK')
    tasks.cleanup.run()
    assert not file.exists() and not partial.exists() and not bundle_path(job['id']).exists()
    assert client.get('/api/files/' + task_id).status_code == 404


def test_upload_body_limit(client):
    assert client.post('/api/cookies/youtube', files={'file': ('cookies.txt', b'x' * (2 * 1024 * 1024 + 1))}).status_code == 413


def test_retryable_worker_failure(client, monkeypatch):
    from app.workers import tasks
    from celery.exceptions import Retry
    import subprocess
    import sys
    class Lock:
        def acquire(self, **_): return True
        def release(self): pass
        def extend(self, *_args, **_kwargs): pass
    monkeypatch.setattr(tasks.cache, 'lock', lambda *args, **kwargs: Lock())
    event = {'error': 'Network timed out', 'retryable': True}
    monkeypatch.setattr(tasks, 'process', lambda _: subprocess.Popen([sys.executable, '-c', 'import json; print(json.dumps(' + repr(event) + '))'], stdout=subprocess.PIPE, text=True, start_new_session=True))
    job = client.post('/api/jobs', json={'urls': ['https://youtu.be/a']}).json()
    with pytest.raises(Retry): tasks.download.run(job['tasks'][0]['id'])
    task = client.get('/api/jobs/' + job['id']).json()['tasks'][0]
    assert task['status'] == 'scheduled' and task['attempts'] == 1


def test_failed_job_still_zips_completed_videos(client):
    import io
    import zipfile
    from app.config import config
    from app.services.bundles import build_bundle
    job = client.post('/api/jobs', json={'urls': ['https://youtu.be/good', 'https://youtu.be/bad'], 'options': {'zip': True}}).json()
    relative = f'downloads/{job["id"]}/{job["tasks"][0]["id"]}/good.mp4'
    file = config.data_dir / relative
    file.parent.mkdir(parents=True)
    file.write_bytes(b'good-video')
    with Session() as db:
        good = db.get(Task, job['tasks'][0]['id'])
        good.status, good.title, good.files = 'completed', 'Video tốt', [relative]
        bad = db.get(Task, job['tasks'][1]['id'])
        bad.status, bad.error = 'failed', 'HTTP 429'
        good.job.status = 'failed'
        db.commit()
    assert build_bundle(job['id']).is_file()
    response = client.get(f'/api/jobs/{job["id"]}/zip')
    assert response.status_code == 200
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert len(archive.namelist()) == 1
        assert archive.namelist()[0].endswith('/Video-tot/good.mp4')
        assert archive.read(archive.namelist()[0]) == b'good-video'


def test_settings_support_unlimited_downloads(client):
    response = client.put('/api/settings', json={'max_file_mb': 0, 'max_duration': 0, 'rate_limit_kbps': 0})
    assert response.status_code == 200
    assert all(response.json()[key] == 0 for key in ('max_file_mb', 'max_duration', 'rate_limit_kbps'))


def test_download_channel_by_filters_without_preview(client, monkeypatch):
    monkeypatch.setattr(routes, 'expand_url', lambda _: ('youtube', 'channel', 'https://youtube.com/@abc/shorts'))
    entries = [
        {'id': 'a', 'url': 'https://youtu.be/a', 'duration': 5, 'view_count': 1000},
        {'id': 'b', 'url': 'https://youtu.be/b', 'duration': 50, 'view_count': 50},
        {'id': 'c', 'url': 'https://youtu.be/c', 'duration': 50, 'view_count': 1000},
        {'id': 'd', 'url': 'https://youtu.be/d', 'duration': None, 'view_count': 1000},
        {'id': 'e', 'url': 'https://youtu.be/e', 'duration': 50, 'view_count': 1000},
    ]
    calls = []

    def scan(url, start, end):
        calls.append((url, start, end))
        return {'entries': entries[start - 1:end]}

    monkeypatch.setattr(routes.EXTRACTORS['youtube'], 'scan', scan)
    response = client.post('/api/jobs', json={
        'channel': {'url': 'https://youtube.com/@abc/shorts', 'tab': 'shorts', 'page_size': 2,
                    'filters': {'max_count': 4, 'min_duration': 10, 'max_duration': 60, 'min_views': 100}},
        'options': {'format': 'mp3', 'zip': True},
    })
    assert response.status_code == 201
    job = response.json()
    assert [t['url'] for t in job['tasks']] == ['https://youtu.be/c']
    assert job['options']['format'] == 'mp3'
    assert job['options']['zip'] is True
    assert calls == [('https://youtube.com/@abc/shorts', 1, 3), ('https://youtube.com/@abc/shorts', 3, 5)]


def test_channel_no_matches_does_not_create_job(client, monkeypatch):
    monkeypatch.setattr(routes, 'scan_channel', lambda _: {'items': [], 'has_more': False})
    response = client.post('/api/jobs', json={'channel': {'url': 'https://youtube.com/@abc'}})
    assert response.status_code == 422
    assert 'No matching videos' in response.json()['detail']
    assert client.get('/api/jobs').json()['items'] == []


@pytest.mark.parametrize('suffix,expected', [('shorts', 'shorts'), ('streams', 'streams'), ('live', 'streams'), ('videos', 'videos')])
def test_channel_job_respects_explicit_url_tab(client, monkeypatch, suffix, expected):
    url = f'https://www.youtube.com/@yyyoungggggg/{suffix}'
    monkeypatch.setattr(routes, 'expand_url', lambda _: ('youtube', 'channel', url))
    scanned = []

    def scan(source, start, end):
        scanned.append(source)
        return {'entries': [{'id': 'a', 'url': 'https://youtu.be/a'}]}

    monkeypatch.setattr(routes.EXTRACTORS['youtube'], 'scan', scan)
    response = client.post('/api/jobs', json={'urls': [], 'channel': {'url': url, 'tab': 'videos'}})
    assert response.status_code == 201
    assert response.json()['total'] == 1
    assert scanned == [f'https://www.youtube.com/@yyyoungggggg/{expected}']
