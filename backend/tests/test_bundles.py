from datetime import datetime
from app.services import bundles


def test_vietnam_time_and_unpadded_date(monkeypatch):
    class Clock:
        @staticmethod
        def now(zone):
            assert str(zone) == 'Asia/Ho_Chi_Minh'
            return datetime(2026, 4, 12, 10, 24, 24, tzinfo=zone)
    monkeypatch.setattr(bundles, 'datetime', Clock)
    assert bundles.bundle_stamp() == '1024241242026'


def test_vietnamese_slugs_and_safe_folders():
    assert bundles.video_slug('Yêu một lần đau') == 'Yeu-mot-lan-dau'
    assert bundles.video_slug('Đừng / yêu_một lần: nữa?!') == 'Dung-yeu-mot-lan-nua'
    assert bundles.video_slug('../../') == 'Video'
    assert bundles.video_slug('CON') == 'Video-CON'
    assert len(bundles.video_slug('a' * 200).encode('utf-8')) <= 80
