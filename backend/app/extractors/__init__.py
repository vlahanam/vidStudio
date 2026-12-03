from app.extractors.youtube import YoutubeExtractor
from app.extractors.tiktok import TiktokExtractor
from app.extractors.douyin import DouyinExtractor
from app.extractors.bilibili import BilibiliExtractor

EXTRACTORS = {item.platform: item for item in (YoutubeExtractor(), TiktokExtractor(), DouyinExtractor(), BilibiliExtractor())}
