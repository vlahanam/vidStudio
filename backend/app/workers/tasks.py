import json
import os
import selectors
import signal
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
import redis
from sqlalchemy import select
from app.config import config
from app.models import Session, Task, Job, now, init_db
from app.services.engine import process
from app.services.jobs import TERMINAL, update_job
from app.services.settings import get_settings
from app.services.security import contained
from app.workers.celery_app import celery

cache = redis.Redis.from_url(config.redis_url)


def stop(proc):
    if proc.poll() is None:
        os.killpg(proc.pid, signal.SIGTERM)
        try: proc.wait(timeout=4)
        except __import__('subprocess').TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()


@celery.task

def dispatch():
    init_db()
    lock = cache.lock('studio:dispatcher', timeout=25, blocking_timeout=0)
    if not lock.acquire(blocking=False): return
    try:
        with Session() as db:
            # Reconcile stale reservations after worker shutdown/crash. Active workers heartbeat a lease.
            candidates = db.scalars(select(Task).where(Task.status.in_(['queued', 'scheduled', 'downloading']))).all()
            for task in candidates:
                if task.job.status in {'paused', 'cancelled'}: continue
                if cache.exists('studio:task:' + task.id): continue
                if task.status != 'queued':
                    if datetime.fromisoformat(task.updated_at) > datetime.now(timezone.utc) - timedelta(seconds=90): continue
                    task.status = 'queued'
                task.status, task.updated_at = 'scheduled', now()
                db.commit()
                try: download.apply_async(args=[task.id], retry=False)
                except Exception:
                    task.status = 'queued'
                    db.commit()
                    break
    finally:
        try: lock.release()
        except redis.exceptions.LockError: pass


@celery.task(bind=True, max_retries=3)
def download(self, task_id: str):
    init_db()
    task_lock = cache.lock('studio:task:' + task_id, timeout=45, blocking_timeout=0)
    if not task_lock.acquire(blocking=False): return
    slot = None
    proc = None
    try:
        settings = get_settings()
        for i in range(settings.concurrency):
            candidate = cache.lock(f'studio:slot:{i}', timeout=45, blocking_timeout=0)
            if candidate.acquire(blocking=False):
                slot = candidate
                break
        if slot is None:
            with Session() as db:
                t = db.get(Task, task_id)
                if t and t.status == 'scheduled':
                    t.status, t.updated_at = 'queued', now()
                    db.commit()
            return
        with Session() as db:
            task = db.get(Task, task_id)
            if not task or task.status in TERMINAL or task.status == 'paused' or task.job.status in {'paused', 'cancelled'}: return
            task.status, task.updated_at = 'downloading', now()
            task.attempts += 1
            update_job(db, task.job)
            db.commit()
            payload = {'action': 'download', 'url': task.url, 'job_id': task.job_id, 'task_id': task.id, 'options': task.job.options}
            control_version = task.control_version
        proc = process(payload)
        selector = selectors.DefaultSelector()
        selector.register(proc.stdout, selectors.EVENT_READ)
        complete, failure, last_lease = None, None, time.monotonic()
        # Nonblocking pipe reader prevents a quiet extractor from delaying pause/cancel.
        os.set_blocking(proc.stdout.fileno(), False)
        import codecs
        decoder = codecs.getincrementaldecoder('utf-8')()
        buffer = ''
        started = time.monotonic()
        while True:
            with Session() as db:
                task = db.get(Task, task_id)
                if task.control_version != control_version or task.status in {'paused', 'cancelled'} or task.job.status in {'paused', 'cancelled'}:
                    stop(proc)
                    return
                task.updated_at = now()
                db.commit()
            if time.monotonic() - last_lease > 10:
                task_lock.extend(45, replace_ttl=True)
                slot.extend(45, replace_ttl=True)
                last_lease = time.monotonic()
            if settings.max_duration and time.monotonic() - started > max(3600, settings.max_duration * 4):
                stop(proc)
                failure = {'error': 'Quá thời gian xử lý / Processing timed out', 'retryable': True}
                break
            for key, _ in selector.select(timeout=0.75):
                raw = os.read(key.fd, 65536)
                chunk = decoder.decode(raw, final=not raw)
                buffer += chunk
                while '\n' in buffer:
                    line, buffer = buffer.split('\n', 1)
                    try: event = json.loads(line)
                    except ValueError: continue
                    if event.get('error'): failure = event
                    elif event.get('event') == 'complete': complete = event
                    else:
                        with Session() as db:
                            t = db.get(Task, task_id)
                            if t.status != 'downloading': continue
                            if event.get('event') == 'progress':
                                t.progress, t.speed, t.eta = event['progress'], event['speed'], event['eta']
                            elif event.get('event') == 'metadata':
                                t.title, t.thumbnail = event['title'], event.get('thumbnail')
                            t.updated_at = now()
                            db.commit()
                if not raw: selector.unregister(key.fileobj)
            if proc.poll() is not None and not selector.get_map(): break
        selector.close()
        with Session() as db:
            t = db.get(Task, task_id)
            if t.control_version != control_version or t.status in {'paused', 'cancelled'}: return
            if complete and not failure:
                t.files = complete['files']
                t.status = 'skipped' if complete.get('skipped') else 'completed'
                t.progress, t.speed, t.eta, t.error = 100, 0, 0, None
            else:
                failure = failure or {'error': 'Worker bị gián đoạn / Download interrupted', 'retryable': True}
                if failure.get('retryable') and self.request.retries < 3:
                    t.status, t.error, t.updated_at = 'scheduled', failure['error'], now()
                    db.commit()
                    # Do not hammer a rate-limited caption endpoint at 5/10/20s.
                    countdown = 60 if '429' in failure['error'] else min(60, 5 * 2 ** self.request.retries)
                    raise self.retry(countdown=countdown)
                t.status, t.error, t.speed, t.eta = 'failed', failure['error'], 0, 0
            t.updated_at = now()
            update_job(db, t.job)
            db.commit()
            if t.job.options.get('zip') and t.job.status in {'completed', 'failed'}:
                pack_job.delay(t.job_id)
    finally:
        if proc: stop(proc)
        for lock in (slot, task_lock):
            if lock:
                try: lock.release()
                except redis.exceptions.LockError: pass


@celery.task
def cleanup():
    init_db()
    cutoff = (datetime.now(timezone.utc) - timedelta(days=get_settings().retention_days)).isoformat()
    with Session() as db:
        for t in db.scalars(select(Task).where(Task.updated_at < cutoff, Task.status.in_(list(TERMINAL)))):
            for relative in t.files:
                try: contained(config.data_dir, relative).unlink(missing_ok=True)
                except (ValueError, OSError): pass
            from app.services.bundles import bundle_path
            bundle_path(t.job_id).unlink(missing_ok=True)
            import shutil
            root = contained(config.data_dir, t.job.options.get('_download_dir', 'downloads')) / t.job_id / t.id
            shutil.rmtree(root, ignore_errors=True)
            if t.files:
                t.files, t.status = [], 'expired'
        db.commit()


@celery.task
def pack_job(job_id: str):
    from app.services.bundles import build_bundle
    lock = cache.lock('studio:bundle:' + job_id, timeout=3600, blocking_timeout=0)
    if not lock.acquire(blocking=False): return
    try: build_bundle(job_id)
    finally:
        try: lock.release()
        except redis.exceptions.LockError: pass
