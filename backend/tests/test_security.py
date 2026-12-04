import pytest
from app.services.security import classify_url, safe_segment, contained, output_template

@pytest.mark.parametrize('url,platform,kind', [
    ('https://youtu.be/abc', 'youtube', 'video'),
    ('https://youtube.com/@abc/videos', 'youtube', 'channel'),
    ('https://youtube.com/playlist?list=abc', 'youtube', 'playlist'),
    ('https://vm.tiktok.com/abc', 'tiktok', 'video'),
    ('https://tiktok.com/@abc', 'tiktok', 'channel'),
    ('https://v.douyin.com/abc', 'douyin', 'video'),
    ('https://douyin.com/user/abc', 'douyin', 'channel'),
    ('https://space.bilibili.com/123', 'bilibili', 'channel'),
    ('https://b23.tv/abc', 'bilibili', 'video'),
])
def test_classify(url, platform, kind):
    assert classify_url(url)[:2] == (platform, kind)

@pytest.mark.parametrize('locale', ['zh-Hans', 'zh-Hant', 'en', 'en-US'])
def test_bilibili_localized_video_url(locale):
    url = f'https://www.bilibili.com/{locale}/video/BV17gyWzfEoD/?p=2&trackid=example'
    assert classify_url(url) == ('bilibili', 'video', 'https://www.bilibili.com/video/BV17gyWzfEoD/?p=2&trackid=example')

@pytest.mark.parametrize('url', ['http://youtube.com/watch?v=x', 'https://youtube.com.evil.com/a', 'https://127.0.0.1/a', 'https://localhost/a', 'https://youtube.com:8080/a', 'https://user:pass@youtube.com/a', 'https://youtube.com\\@evil.com/a', 'file:///etc/passwd', 'https://youtube.com/'])
def test_reject(url):
    with pytest.raises(ValueError): classify_url(url)


def test_unicode_filename(tmp_path):
    value = output_template('{platform}/{uploader}/{title}_{id}.{ext}', {'uploader': '../你好', 'title': 'Việt Nam 🎬 / CON', 'id': 'abc'}, 'youtube')
    assert 'Việt Nam' in value and '你好' in value and '🎬' not in value
    assert contained(tmp_path, value).is_relative_to(tmp_path)
    assert safe_segment('CON') == '_CON'
    with pytest.raises(ValueError): contained(tmp_path, '../secret')
    with pytest.raises(ValueError): output_template('../{title}.{ext}', {}, 'youtube')


def test_private_dns_blocked(monkeypatch):
    from app.services.security import ensure_public
    import socket
    for address in ['127.0.0.1', '10.0.0.1', '169.254.169.254', '::1', 'fc00::1']:
        monkeypatch.setattr(socket, 'getaddrinfo', lambda *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, '', (address, 443))])
        with pytest.raises(ValueError): ensure_public('www.youtube.com')


def test_short_redirect_to_private_host_rejected(monkeypatch):
    from app.services import security
    import httpx
    monkeypatch.setattr(security, 'ensure_public', lambda _: None)
    class Client:
        def __init__(self, **_): pass
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def get(self, url):
            return httpx.Response(302, headers={'location': 'https://127.0.0.1/secret'}, request=httpx.Request('GET', url))
    monkeypatch.setattr(security.httpx, 'Client', Client)
    with pytest.raises(ValueError): security.expand_url('https://vm.tiktok.com/abc')
