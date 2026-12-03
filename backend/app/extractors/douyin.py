from app.extractors.base import Extractor


class DouyinExtractor(Extractor):
    platform = 'douyin'
    # The subprocess runner tries yt-dlp first, then douyin_fallback.
