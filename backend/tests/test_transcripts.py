from types import SimpleNamespace
from pathlib import Path
import pytest

from app.api.schemas import Options
from app.services.transcripts import transcript_language, transcript_text


def test_defaults_and_language_fallback():
    assert Options().thumbnail and Options().transcript
    assert transcript_language({'subtitles': {'live_chat': [{}]}}) is None
    assert transcript_language({'subtitles': {'danmaku': [{'ext': 'xml'}]}}) is None
    assert transcript_language({'subtitles': {'danmaku': [{'ext': 'xml'}], 'zh-CN': [{}]}}) == 'zh-CN'
    assert transcript_language({'subtitles': {'vi': [], 'ja': [{}]}}) == 'ja'
    assert transcript_language({'subtitles': {'fr': [{}], 'en-US': [{}]}, 'automatic_captions': {'vi': [{}]}}) == 'en-US'


def test_original_captions_preferred_over_machine_translations():
    info = {'automatic_captions': {
        'vi': [{'url': 'https://example.com/captions?lang=ko&tlang=vi'}],
        'ko': [{'url': 'https://example.com/captions?lang=ko'}],
        'ko-orig': [{'url': 'https://example.com/captions?lang=ko'}],
    }}
    assert transcript_language(info) == 'ko-orig'


def test_text_removes_timing_markup_and_rolling_duplicates():
    captions = '1\r\n00:00:00,000 --> 00:00:02,000\r\n<b>Xin chào</b>\r\n\r\n2\r\n00:00:02,000 --> 00:00:04,000\r\nXin chào\r\nFPT &amp; bạn\r\n'
    assert transcript_text(captions) == 'Xin chào\nFPT & bạn\n'
    assert transcript_text('') == ''


def test_transcript_postprocessor_registers_file_for_move(tmp_path):
    from app.services.runner import TranscriptPP
    sub = tmp_path / 'video.vi.srt'
    sub.write_text('1\n00:00:00,000 --> 00:00:01,000\nXin chào\n', encoding='utf-8')
    destination = tmp_path / 'final' / sub.name
    info = {'requested_subtitles': {'vi': {'filepath': str(sub)}}, '__files_to_move': {str(sub): str(destination)}}
    TranscriptPP().run(info)
    assert sub.with_suffix('.txt').read_text(encoding='utf-8') == 'Xin chào\n'
    assert info['__files_to_move'][str(sub.with_suffix('.txt'))] == str(destination.with_suffix('.txt'))


def test_runner_skips_missing_transcript_before_download(monkeypatch, tmp_path):
    from app.services import runner
    events = []

    class FakeYDL:
        def __init__(self, opts): self.params = opts
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def add_post_processor(self, _): pass
        def extract_info(self, *_args, **_kwargs): return {'id': 'no-captions', 'title': 'No captions'}
        def process_ie_result(self, *_args, **_kwargs): raise AssertionError('Video must be skipped')

    monkeypatch.setattr(runner, 'SessionYoutubeDL', FakeYDL)
    monkeypatch.setattr(runner, 'expand_url', lambda url: ('youtube', 'video', url))
    monkeypatch.setattr(runner, 'config', SimpleNamespace(data_dir=tmp_path))
    monkeypatch.setattr(runner, 'emit', events.append)
    monkeypatch.setattr(runner, 'get_settings', lambda: SimpleNamespace(proxy='', download_dir='downloads', max_file_mb=100, rate_limit_kbps=0))
    runner.main({'action': 'download', 'url': 'https://youtu.be/no-captions', 'job_id': 'job', 'task_id': 'task', 'options': {}})
    assert events == [{'event': 'complete', 'files': [], 'skipped': True}]
    assert not (tmp_path / 'archive').exists()


@pytest.mark.parametrize('part', [1, 'all'])
def test_bilibili_downloads_parts_without_captions(monkeypatch, tmp_path, part):
    from app.services import runner
    events, languages = [], []
    entries = [
        {'id': 'part1', 'title': 'With captions', 'subtitles': {'zh-CN': [{}]}},
        {'id': 'part2', 'title': 'Without captions', 'subtitles': {'danmaku': [{'ext': 'xml'}]}},
    ]
    if part == 1:
        entries = entries[1:]

    class FakeYDL:
        def __init__(self, opts): self.params = opts
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def add_post_processor(self, _): pass
        def extract_info(self, *_args, **_kwargs): return {'entries': entries}
        def process_ie_result(self, *_args, **_kwargs):
            languages.append(self.params['subtitleslangs'])
            assert self.params['writesubtitles'] == bool(self.params['subtitleslangs'])
            assert self.params['writeautomaticsub'] == bool(self.params['subtitleslangs'])
            path = Path(self.params['outtmpl']['default'].replace('%(ext)s', 'mp4'))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'media')

    monkeypatch.setattr(runner, 'SessionYoutubeDL', FakeYDL)
    monkeypatch.setattr(runner, 'expand_url', lambda url: ('bilibili', 'video', url))
    monkeypatch.setattr(runner, 'config', SimpleNamespace(data_dir=tmp_path))
    monkeypatch.setattr(runner, 'emit', events.append)
    monkeypatch.setattr(runner, 'get_settings', lambda: SimpleNamespace(proxy='', download_dir='downloads', max_file_mb=0, max_duration=0, rate_limit_kbps=0, filename_template='{id}.{ext}'))
    runner.main({'action': 'download', 'url': 'https://www.bilibili.com/video/BV17gyWzfEoD/', 'job_id': 'job', 'task_id': 'task', 'options': {'transcript': True, 'part': part}})
    assert languages == ([['zh\\-CN'], []] if part == 'all' else [[]])
    assert events[-1]['skipped'] is False
    assert len(events[-1]['files']) == len(entries)


def test_real_ytdlp_writes_transcript_and_keeps_thumbnail(tmp_path):
    from app.services.runner import SessionYoutubeDL, TranscriptPP
    # Existing media and thumbnail avoid network access while exercising the
    # real subtitle writer, converters, postprocessors and final file moves.
    (tmp_path / 'video.mp4').write_bytes(b'existing media')
    (tmp_path / 'video.jpg').write_bytes(b'existing thumbnail')
    info = {
        'id': 'video', 'title': 'Test', 'extractor': 'test',
        'url': 'https://example.com/video.mp4', 'ext': 'mp4',
        'thumbnail': 'https://example.com/video.jpg',
        'subtitles': {'vi': [{'ext': 'srt', 'data': '1\n00:00:00,000 --> 00:00:01,000\nXin chào\n'}]},
    }
    with SessionYoutubeDL({
        'quiet': True, 'outtmpl': str(tmp_path / '%(id)s.%(ext)s'),
        'overwrites': False,
        'writesubtitles': True, 'subtitleslangs': ['vi'], 'writethumbnail': True,
        'postprocessors': [{'key': 'FFmpegSubtitlesConvertor', 'format': 'srt'}],
    }) as ydl:
        ydl.add_post_processor(TranscriptPP(ydl))
        ydl.process_ie_result(info, download=True)
    assert (tmp_path / 'video.vi.txt').read_text(encoding='utf-8') == 'Xin chào\n'
    assert {p.suffix for p in tmp_path.iterdir()} >= {'.mp4', '.jpg', '.srt', '.txt'}


def test_zero_limits_allow_large_long_video(monkeypatch, tmp_path):
    from app.services import runner
    events, parameters = [], {}

    class FakeYDL:
        def __init__(self, opts):
            self.params = opts
            parameters.update(opts)
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def extract_info(self, *_args, **_kwargs):
            return {'id': 'large', 'title': 'Long video', 'duration': 10000000, 'filesize': 10**13}
        def process_ie_result(self, *_args, **_kwargs):
            path = Path(self.params['outtmpl']['default'].replace('%(ext)s', 'mp4'))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'media')
            self.params['progress_hooks'][0]({'status': 'finished', 'downloaded_bytes': 10**13})

    monkeypatch.setattr(runner, 'SessionYoutubeDL', FakeYDL)
    monkeypatch.setattr(runner, 'expand_url', lambda url: ('youtube', 'video', url))
    monkeypatch.setattr(runner, 'config', SimpleNamespace(data_dir=tmp_path))
    monkeypatch.setattr(runner, 'emit', events.append)
    monkeypatch.setattr(runner, 'get_settings', lambda: SimpleNamespace(proxy='', download_dir='downloads', max_file_mb=0, max_duration=0, rate_limit_kbps=0, filename_template='{title}_{id}.{ext}'))
    runner.main({'action': 'download', 'url': 'https://youtu.be/large', 'job_id': 'job', 'task_id': 'task', 'options': {'transcript': False}})
    assert parameters['max_filesize'] is None and parameters['ratelimit'] is None
    assert events[-1]['event'] == 'complete' and events[-1]['files']
