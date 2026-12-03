def friendly_error(message: str) -> str:
    text = message.lower()
    if any(x in text for x in ('private', 'members-only', 'vip', 'login', 'sign in', 'cookies', 'po token', '403', 'fresh cookies')):
        return 'Nội dung cần đăng nhập hoặc bị nền tảng chặn. Hãy cập nhật cookies, thử proxy hoặc kiểm tra quyền truy cập / Login or platform verification required; update cookies or proxy.'
    if any(x in text for x in ('removed', 'deleted', 'not available', 'unavailable', '404')):
        return 'Video đã bị xóa, riêng tư hoặc không khả dụng / Video unavailable.'
    if any(x in text for x in ('geo', 'country', 'region')):
        return 'Video giới hạn khu vực. Kiểm tra proxy / Region restricted; check proxy.'
    if any(x in text for x in ('slideshow', '/photo/')):
        return 'Chưa hỗ trợ bài ảnh/slideshow TikTok / TikTok photo posts are not supported.'
    if any(x in text for x in ('timed out', 'network', 'connection', '429', '502', '503')):
        return 'Lỗi mạng hoặc giới hạn truy cập. Thử lại sau / Network error or rate limit; retry later.'
    if 'size_limit' in text or 'duration_limit' in text:
        return 'Video vượt giới hạn dung lượng hoặc thời lượng trong Cài đặt / Size or duration limit exceeded.'
    return 'Không thể xử lý video. Cập nhật yt-dlp, kiểm tra cookies và URL / Extraction failed; update yt-dlp and check cookies and URL.'


def retryable(message: str) -> bool:
    return any(x in message.lower() for x in ('timed out', 'network', 'connection', '429', '500', '502', '503', '504', 'temporarily'))
