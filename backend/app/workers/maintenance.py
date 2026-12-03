import os
import shutil
import subprocess
import sys
from uuid import uuid4
from app.config import config
from app.workers.celery_app import celery
from app.workers.tasks import cache


@celery.task(name='app.workers.maintenance.update_engine_task')
def update_engine_task():
    lock = cache.lock('studio:engine-update', timeout=600, blocking_timeout=0)
    if not lock.acquire(blocking=False): return 'Update already in progress'
    root = config.data_dir / 'engine'
    root.mkdir(exist_ok=True)
    target = root / ('release-' + uuid4().hex)
    try:
        result = subprocess.run([sys.executable, '-m', 'pip', 'install', '--upgrade', '--target', str(target), 'yt-dlp[default]'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=480)
        if result.returncode: raise RuntimeError('Không cập nhật được yt-dlp / Update failed')
        temp = root / ('link-' + uuid4().hex)
        temp.symlink_to(target.name, target_is_directory=True)
        os.replace(temp, root / 'current')
        from app.api.routes import engine_version
        return engine_version()
    except Exception:
        shutil.rmtree(target, ignore_errors=True)
        raise RuntimeError('Không cập nhật được yt-dlp. Kiểm tra kết nối mạng / Check network connection.') from None
    finally:
        try: lock.release()
        except Exception: pass
