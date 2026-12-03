from fastapi.testclient import TestClient
from app.main import app
from app.extractors import EXTRACTORS
from app.api import routes


def test_resolve_four_platforms(monkeypatch):
    monkeypatch.setattr(routes, 'expand_url', lambda u: __import__('app.services.security', fromlist=['classify_url']).classify_url(u))
    for platform, url in [('youtube', 'https://youtube.com/watch?v=a'), ('tiktok', 'https://tiktok.com/@a/video/1'), ('douyin', 'https://douyin.com/video/1'), ('bilibili', 'https://bilibili.com/video/BV1')]:
        monkeypatch.setattr(EXTRACTORS[platform], 'resolve', lambda _: {'id': '1', 'title': 'Mock video', 'duration': 10})
        result = routes.resolve(routes.URLRequest(url=url))
        assert result['platform'] == platform and result['title'] == 'Mock video'
