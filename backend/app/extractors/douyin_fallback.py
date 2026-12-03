"""Best-effort public Douyin web endpoint; no signing or access-control bypass."""
import re
from yt_dlp import YoutubeDL
from yt_dlp.networking import Request


def extract_douyin(ydl: YoutubeDL, url: str) -> dict:
    match = re.search(r'/(?:video|note)/(\d+)', url)
    if not match:
        raise ValueError('Douyin channel fallback unavailable; update cookies and yt-dlp')
    req = Request('https://www.douyin.com/aweme/v1/web/aweme/detail/?aweme_id=' + match[1], headers={'Referer': 'https://www.douyin.com/', 'User-Agent': 'Mozilla/5.0'})
    with ydl.urlopen(req) as response:
        import json
        data = json.loads(response.read(4 * 1024 * 1024))
    item = data.get('aweme_detail') or {}
    video = item.get('video') or {}
    urls = (video.get('play_addr') or {}).get('url_list') or []
    if not urls:
        raise ValueError('Douyin requires fresh cookies; public endpoint unavailable')
    return {'id': match[1], 'title': item.get('desc') or match[1], 'uploader': (item.get('author') or {}).get('nickname', 'Douyin'), 'duration': video.get('duration', 0) / 1000, 'timestamp': item.get('create_time'), 'thumbnail': ((video.get('cover') or {}).get('url_list') or [None])[0], 'url': urls[0], 'ext': 'mp4', 'webpage_url': url, 'extractor_key': 'Douyin'}
