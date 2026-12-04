YOUTUBE_AUTH_MISSING = 'YouTube yêu cầu đăng nhập cho video này nên hiện không tải được ở chế độ ẩn danh. Hãy thử video khác có thể xem khi chưa đăng nhập / YouTube requires sign-in for this video; anonymous download is unavailable. Try a video accessible while signed out.'
YOUTUBE_AUTH_REJECTED = 'YouTube yêu cầu đăng nhập nhưng cookies hiện tại không được chấp nhận cho video này. Xuất lại cookies từ tài khoản xem được video, tải lên trong Cài đặt → YouTube, rồi bấm Thử lại / YouTube rejected this session; refresh cookies from an account with access, then retry.'
AUTH_REQUIRED = 'Nền tảng yêu cầu đăng nhập hoặc xác minh. Tải lên cookies.txt trong Cài đặt → Cookies & quyền truy cập, rồi bấm Thử lại / Sign-in required; upload or refresh platform cookies in Settings, then retry.'
ACCESS_DENIED = 'Video riêng tư hoặc chỉ dành cho thành viên. Cần cookies của tài khoản có quyền xem video / Private or members-only video; an account with access is required.'
PO_TOKEN_REQUIRED = 'YouTube yêu cầu PO Token cho phiên tải này. Cookies có thể chưa đủ; cần cấu hình PO Token theo hướng dẫn yt-dlp / YouTube PO Token required; cookies alone may not be sufficient.'
FORBIDDEN = 'Máy chủ video từ chối truy cập (HTTP 403). Cập nhật yt-dlp trong Cài đặt; nếu vẫn lỗi, kiểm tra phiên đăng nhập và quyền xem video / Video server denied access (HTTP 403); update yt-dlp and check session and access.'
UNAVAILABLE = 'Video đã bị xóa, riêng tư hoặc không khả dụng / Video unavailable.'
REGION = 'Video giới hạn khu vực. Kiểm tra proxy / Region restricted; check proxy.'
PHOTO = 'Chưa hỗ trợ bài ảnh/slideshow TikTok / TikTok photo posts are not supported.'
NETWORK = 'Lỗi mạng hoặc giới hạn truy cập. Thử lại sau / Network error or rate limit; retry later.'
SUBTITLE_RATE_LIMIT = 'YouTube đang giới hạn tải phụ đề (HTTP 429). Ứng dụng sẽ chờ rồi thử lại; nếu vẫn lỗi, hãy thử lại sau / Subtitle server rate limit (HTTP 429); waiting before retry.'
RATE_LIMIT = 'Nền tảng đang giới hạn truy cập (HTTP 429). Hãy đợi rồi thử lại / Platform rate limit (HTTP 429); wait before retrying.'
LIMIT = 'Video vượt giới hạn dung lượng hoặc thời lượng trong Cài đặt / Size or duration limit exceeded.'
FAILED = 'Không thể xử lý video. Cập nhật yt-dlp, kiểm tra cookies và URL / Extraction failed; update yt-dlp and check cookies and URL.'

SAFE_MESSAGES = frozenset((YOUTUBE_AUTH_MISSING, YOUTUBE_AUTH_REJECTED, AUTH_REQUIRED, ACCESS_DENIED,
                           PO_TOKEN_REQUIRED, FORBIDDEN, UNAVAILABLE, REGION, PHOTO, NETWORK, SUBTITLE_RATE_LIMIT, RATE_LIMIT, LIMIT, FAILED))


def friendly_error(message: str, *, platform: str | None = None, cookies_available: bool | None = None) -> str:
    # Extraction runs in a subprocess. Routes may map its already-safe message again.
    if message in SAFE_MESSAGES:
        return message
    text = message.lower()
    if '429' in text or 'too many requests' in text:
        return SUBTITLE_RATE_LIMIT if 'subtitle' in text else RATE_LIMIT
    if any(x in text for x in ('geo', 'country', 'region')):
        return REGION
    if any(x in text for x in ('private video', 'video is private', 'video has been set to private', 'members-only', 'members only', 'vip')):
        return ACCESS_DENIED
    if any(x in text for x in ('po token', 'po_token', 'proof of origin')):
        return PO_TOKEN_REQUIRED
    if any(x in text for x in ('login', 'sign in', 'sign-in', 'cookies', 'confirm you’re not a bot', "confirm you're not a bot")):
        if platform == 'youtube' and cookies_available is not None:
            return YOUTUBE_AUTH_REJECTED if cookies_available else YOUTUBE_AUTH_MISSING
        return AUTH_REQUIRED
    if '403' in text:
        return FORBIDDEN
    if any(x in text for x in ('removed', 'deleted', 'not available', 'unavailable', '404')):
        return UNAVAILABLE
    if any(x in text for x in ('slideshow', '/photo/')):
        return PHOTO
    if any(x in text for x in ('timed out', 'network', 'connection', '429', '502', '503')):
        return NETWORK
    if 'size_limit' in text or 'duration_limit' in text:
        return LIMIT
    return FAILED


def retryable(message: str) -> bool:
    return any(x in message.lower() for x in ('timed out', 'network', 'connection', '429', '500', '502', '503', '504', 'temporarily'))
