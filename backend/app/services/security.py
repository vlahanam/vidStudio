import ipaddress
import re
import socket
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from urllib.request import getproxies
import httpx

HOSTS = {
    'youtube': {'youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com', 'youtu.be'},
    'tiktok': {'tiktok.com', 'www.tiktok.com', 'm.tiktok.com', 'vm.tiktok.com', 'vt.tiktok.com'},
    'douyin': {'douyin.com', 'www.douyin.com', 'v.douyin.com', 'iesdouyin.com', 'www.iesdouyin.com'},
    'bilibili': {'bilibili.com', 'www.bilibili.com', 'm.bilibili.com', 'space.bilibili.com', 'b23.tv'},
}
SHORT_HOSTS = {'youtu.be', 'vm.tiktok.com', 'vt.tiktok.com', 'v.douyin.com', 'b23.tv'}


def classify_url(url: str) -> tuple[str, str, str]:
    if len(url) > 2048 or re.search(r'[\s\\\x00-\x1f\x7f]', url):
        raise ValueError('URL không hợp lệ / Invalid URL')
    try:
        p = urlsplit(url)
        if p.scheme != 'https' or p.username or p.password or p.port not in (None, 443):
            raise ValueError()
        host = (p.hostname or '').lower()
        platform = next(k for k, hosts in HOSTS.items() if host in hosts)
    except (ValueError, StopIteration):
        raise ValueError('Chỉ hỗ trợ URL HTTPS của YouTube, TikTok, Douyin, Bilibili.') from None
    path = p.path or '/'
    if platform == 'bilibili' and host in {'bilibili.com', 'www.bilibili.com', 'm.bilibili.com'}:
        # Localized links otherwise fall through to yt-dlp's generic extractor.
        path = re.sub(r'^/(?:[a-z]{2}(?:-[A-Za-z]{2,4})?)/(?=video/)', '/', path)
    if path == '/' and host not in SHORT_HOSTS:
        raise ValueError('Hãy nhập URL video, kênh hoặc playlist cụ thể.')
    kind = 'video'
    if platform == 'youtube':
        if path == '/playlist':
            kind = 'playlist'
        elif path.startswith(('/@', '/channel/', '/c/', '/user/')):
            kind = 'channel'
    elif platform == 'tiktok' and path.startswith('/@') and '/video/' not in path and '/photo/' not in path:
        kind = 'channel'
    elif platform == 'douyin' and path.startswith('/user/'):
        kind = 'channel'
    elif platform == 'bilibili' and (host == 'space.bilibili.com' or '/medialist/' in path or '/lists/' in path):
        kind = 'channel'
    return platform, kind, urlunsplit(('https', host, path, p.query, ''))


def ensure_public(host: str):
    addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
        raise ValueError('Địa chỉ nội bộ bị chặn / Private network address blocked')


def expand_url(url: str) -> tuple[str, str, str]:
    platform, kind, clean = classify_url(url)
    ensure_public(urlsplit(clean).hostname)
    if urlsplit(clean).hostname not in SHORT_HOSTS:
        return platform, kind, clean
    # Each redirect is allowlisted and checked before opening the next request.
    with httpx.Client(follow_redirects=False, trust_env=False, timeout=15) as client:
        for _ in range(6):
            response = client.get(clean)
            if response.is_redirect:
                clean = str(response.url.join(response.headers['location']))
                platform, kind, clean = classify_url(clean)
                ensure_public(urlsplit(clean).hostname)
            else:
                response.raise_for_status()
                return platform, kind, clean
    raise ValueError('Quá nhiều chuyển hướng / Too many redirects')


def safe_segment(value: str, length: int = 100) -> str:
    value = unicodedata.normalize('NFC', str(value))
    value = ''.join(c for c in value if unicodedata.category(c)[0] not in {'C', 'S'})
    value = re.sub(r'[<>:"/\\|?*]', '_', value).strip(' .')[:length].strip(' .')
    if not value or value in {'.', '..'}:
        return 'untitled'
    if value.split('.')[0].upper() in {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}:
        return '_' + value
    return value


def contained(root: Path, relative: str) -> Path:
    target = (root / relative).resolve()
    if not target.is_relative_to(root.resolve()):
        raise ValueError('Đường dẫn không hợp lệ / Invalid file path')
    return target


def validate_template(template: str) -> str:
    fields = {'platform', 'uploader', 'upload_date', 'title', 'id', 'ext'}
    if template.startswith('/') or '\\' in template or '..' in template or len(template) > 300:
        raise ValueError('Mẫu tên file không hợp lệ.')
    rest = re.sub(r'\{(\w+)\}', lambda m: '' if m[1] in fields else '\x00', template)
    if any(c in rest for c in '{}%\x00') or not template.endswith('.{ext}'):
        raise ValueError('Dùng {platform}/{uploader}/{upload_date}_{title}_{id}.{ext}')
    return template


def output_template(template: str, info: dict, platform: str) -> str:
    validate_template(template)
    values = {k: safe_segment(info.get(k) or ('unknown' if k == 'upload_date' else 'untitled')) for k in ('uploader', 'upload_date', 'title', 'id')}
    values['platform'] = platform
    values['ext'] = '%(ext)s'
    return '/'.join(safe_segment(part, 180).replace('%(ext)s', '%(ext)s') for part in template.format(**{**values, 'ext': 'EXTENSION_TOKEN'}).split('/')).replace('EXTENSION_TOKEN', '%(ext)s').replace('%', '%%').replace('%%(ext)s', '%(ext)s')
