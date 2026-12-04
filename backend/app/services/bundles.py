import os
import hashlib
import re
import tempfile
import unicodedata
import zipfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from app.config import config
from app.models import Job, Session
from app.services.security import contained


LAYOUT = b'vidstudio-slug-v2:'


def compact_name(name: str, budget: int, suffix: str = '') -> str:
    """Keep ZIP paths within Explorer's UTF-8 path limits without collisions."""
    name = unicodedata.normalize('NFC', name)
    if len(name.encode('utf-8')) <= budget:
        return name
    tag = '-' + hashlib.sha256(name.encode('utf-8')).hexdigest()[:8]
    tail = tag + suffix
    stem = name[:-len(suffix)] if suffix else name
    return stem.encode('utf-8')[:budget - len(tail.encode('utf-8'))].decode('utf-8', errors='ignore') + tail


def video_slug(title: str) -> str:
    title = unicodedata.normalize('NFKD', title.replace('đ', 'd').replace('Đ', 'D'))
    title = ''.join(c for c in title if not unicodedata.combining(c))
    title = unicodedata.normalize('NFC', title)
    slug = re.sub(r'[\W_]+', '-', title, flags=re.UNICODE).strip('-') or 'Video'
    slug = compact_name(slug, 80).rstrip('-')
    if re.fullmatch(r'CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]', slug, re.I):
        slug = 'Video-' + slug
    return slug


def bundle_stamp() -> str:
    local = datetime.now(ZoneInfo('Asia/Ho_Chi_Minh'))
    # Day and month have no leading zero, matching 1024241242026.
    return local.strftime('%H%M%S') + f'{local.day}{local.month}{local.year}'


def cached_bundle_name(path: Path) -> str | None:
    try:
        with zipfile.ZipFile(path) as archive:
            if archive.comment.startswith(LAYOUT):
                stamp = archive.comment[len(LAYOUT):].decode('ascii')
                if re.fullmatch(r'\d{12,14}', stamp):
                    return stamp + '.zip'
    except (OSError, zipfile.BadZipFile, UnicodeError):
        pass
    return None


def bundle_entries(job: Job) -> list[tuple[str, str]]:
    entries = []
    folders = set()
    for task in job.tasks:
        if task.status != 'completed' or not task.files:
            continue
        base = video_slug(task.title or Path(task.files[0]).stem)
        folder, index = base, 2
        while folder.casefold() in folders:
            folder, index = f'{base}-{index}', index + 1
        folders.add(folder.casefold())
        filenames = set()
        for relative in task.files:
            file = Path(relative)
            # 14-byte timestamp + separators + 80-byte folder + 140-byte name
            # stays below 240 bytes, including multibyte Korean/Chinese titles.
            suffix = file.suffix if len(file.suffix.encode('utf-8')) <= 20 else ''
            name, index = compact_name(file.name, 140, suffix), 2
            safe_file = Path(name)
            while name.casefold() in filenames:
                name, index = f'{safe_file.stem}-{index}{safe_file.suffix}', index + 1
            filenames.add(name.casefold())
            entries.append((relative, f'{folder}/{name}'))
    return entries


def write_bundle(path: Path | str, entries: list[tuple[str, str]]) -> str:
    stamp = bundle_stamp()
    with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_STORED, allowZip64=True) as archive:
        archive.comment = LAYOUT + stamp.encode('ascii')
        for relative, name in entries:
            source = contained(config.data_dir, relative)
            if source.is_file():
                archive.write(source, arcname=f'{stamp}/{name}')
    return stamp + '.zip'


def bundle_path(job_id: str) -> Path:
    return contained(config.data_dir / 'bundles', job_id + '.zip')


def build_bundle(job_id: str) -> Path | None:
    with Session() as db:
        job = db.get(Job, job_id)
        if not job or any(t.status in {'queued', 'scheduled', 'downloading', 'paused'} for t in job.tasks): return None
        entries = bundle_entries(job)
    if not entries: return None
    target = bundle_path(job_id)
    target.parent.mkdir(exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=target.parent, suffix='.tmp')
    os.close(fd)
    try:
        write_bundle(temp, entries)
        os.chmod(temp, 0o600)
        os.replace(temp, target)
        return target
    finally: Path(temp).unlink(missing_ok=True)
