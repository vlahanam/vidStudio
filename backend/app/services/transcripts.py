"""Choose a caption language and turn SRT captions into readable text."""
import html
import re
from urllib.parse import parse_qs, urlsplit


def transcript_language(info: dict) -> str | None:
    # Bilibili's danmaku XML is viewer commentary, not speech captions, and
    # ffmpeg cannot convert it into a transcript.
    excluded = {'live_chat', 'danmaku'}
    manual = {k: v for k, v in (info.get('subtitles') or {}).items() if v and k not in excluded}
    automatic = {k: v for k, v in (info.get('automatic_captions') or {}).items() if v and k not in excluded}
    native = {k: v for k, v in automatic.items() if any(not parse_qs(urlsplit(t.get('url', '')).query).get('tlang') for t in v)}
    # Translated automatic captions make extra server requests and can fail with
    # 429 even when the original transcript is available.
    languages = manual or native or automatic
    for preferred in ('vi', 'en', 'zh'):
        for lang in languages:
            if lang == preferred or lang.startswith(preferred + '-'):
                return lang
    return next((lang for lang in languages if lang.endswith('-orig')), next(iter(languages), None))


def transcript_text(captions: str) -> str:
    lines = []
    previous = []
    for block in re.split(r'\n\s*\n', captions.replace('\r\n', '\n').strip()):
        body = block.splitlines()
        timing = next((i for i, line in enumerate(body) if '-->' in line), None)
        if timing is None:
            continue
        current = []
        for line in body[timing + 1:]:
            text = html.unescape(re.sub(r'<[^>]*>|\{\\[^}]*\}', '', line)).strip()
            if text:
                current.append(text)
        # Automatic captions often repeat the previous cue's trailing lines.
        overlap = 0
        for size in range(1, min(len(previous), len(current)) + 1):
            if previous[-size:] == current[:size]:
                overlap = size
        lines.extend(current[overlap:])
        previous = current
    return '\n'.join(lines) + '\n' if lines else ''
