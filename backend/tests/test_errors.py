import pytest

from app.services.errors import (
    ACCESS_DENIED, AUTH_REQUIRED, FORBIDDEN, PO_TOKEN_REQUIRED, REGION,
    SAFE_MESSAGES, SUBTITLE_RATE_LIMIT, RATE_LIMIT, YOUTUBE_AUTH_MISSING, YOUTUBE_AUTH_REJECTED, friendly_error, retryable,
)


def test_youtube_authentication_depends_on_uploaded_session():
    raw = 'ERROR: [youtube] video: Please sign in. Use --cookies for authentication.'
    assert friendly_error(raw, platform='youtube', cookies_available=False) == YOUTUBE_AUTH_MISSING
    assert friendly_error(raw, platform='youtube', cookies_available=True) == YOUTUBE_AUTH_REJECTED
    assert friendly_error(raw, platform='tiktok', cookies_available=False) == AUTH_REQUIRED
    assert not retryable(raw)


@pytest.mark.parametrize(('raw', 'expected'), [
    ('HTTP Error 403: Forbidden', FORBIDDEN),
    ('This video is available to members-only. Use cookies', ACCESS_DENIED),
    ('This video is private. Sign in if you have access', ACCESS_DENIED),
    ('This video is not available in your country', REGION),
    ('A PO Token is required for this client; HTTP 403', PO_TOKEN_REQUIRED),
])
def test_access_errors_are_not_all_reported_as_missing_cookies(raw, expected):
    assert friendly_error(raw, platform='youtube', cookies_available=False) == expected


@pytest.mark.parametrize('message', SAFE_MESSAGES)
def test_safe_subprocess_errors_survive_route_mapping(message):
    assert friendly_error(message) == message


def test_authentication_error_never_exposes_original_secrets():
    message = friendly_error('Please sign in: https://example.com/?token=secret; cookies=sensitive',
                             platform='youtube', cookies_available=False)
    assert 'secret' not in message and 'sensitive' not in message


def test_caption_rate_limit_is_specific_and_retryable():
    assert friendly_error("Unable to download video subtitles for 'vi': HTTP Error 429") == SUBTITLE_RATE_LIMIT
    assert friendly_error('HTTP Error 429: Too Many Requests') == RATE_LIMIT
    assert retryable(SUBTITLE_RATE_LIMIT) and retryable(RATE_LIMIT)
