import os
import tempfile
import zipfile
from pathlib import Path
from app.config import config
from app.models import Job, Session
from app.services.security import contained


def bundle_path(job_id: str) -> Path:
    return contained(config.data_dir / 'bundles', job_id + '.zip')


def build_bundle(job_id: str) -> Path | None:
    with Session() as db:
        job = db.get(Job, job_id)
        if not job or any(t.status in {'queued', 'scheduled', 'downloading', 'paused'} for t in job.tasks): return None
        files = [p for t in job.tasks if t.status == 'completed' for p in t.files]
    if not files: return None
    target = bundle_path(job_id)
    target.parent.mkdir(exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=target.parent, suffix='.tmp')
    os.close(fd)
    try:
        with zipfile.ZipFile(temp, 'w', compression=zipfile.ZIP_STORED, allowZip64=True) as archive:
            for relative in files:
                path = contained(config.data_dir, relative)
                if path.is_file(): archive.write(path, arcname='/'.join(Path(relative).parts[2:]))
        os.chmod(temp, 0o600)
        os.replace(temp, target)
        return target
    finally: Path(temp).unlink(missing_ok=True)
