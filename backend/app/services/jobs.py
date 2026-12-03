from sqlalchemy import select
from app.models import Job, Task, Session

TERMINAL = {'completed', 'failed', 'cancelled', 'skipped', 'expired'}


def update_job(db, job: Job):
    db.flush()
    states = [t.status for t in job.tasks]
    if job.status in {'paused', 'cancelled'}:
        return
    if states and all(s in TERMINAL for s in states):
        job.status = 'failed' if 'failed' in states else 'completed'
    elif 'downloading' in states:
        job.status = 'downloading'
    else:
        job.status = 'queued'


def serialize_task(task: Task) -> dict:
    return {key: getattr(task, key) for key in ('id', 'job_id', 'url', 'platform', 'title', 'thumbnail', 'status', 'progress', 'speed', 'eta', 'attempts', 'error', 'created_at', 'updated_at')} | {'files': [{'name': p.rsplit('/', 1)[-1], 'index': i} for i, p in enumerate(task.files)]}


def serialize_job(job: Job, include_tasks=True) -> dict:
    tasks = job.tasks
    done = sum(t.status in {'completed', 'skipped', 'expired'} for t in tasks)
    progress = sum(100 if t.status in {'completed', 'skipped', 'expired'} else t.progress for t in tasks) / max(1, len(tasks))
    result = {'id': job.id, 'name': job.name, 'status': job.status, 'created_at': job.created_at, 'options': job.options, 'total': len(tasks), 'done': done, 'progress': round(progress, 1), 'platforms': sorted({t.platform for t in tasks})}
    if include_tasks:
        result['tasks'] = [serialize_task(t) for t in tasks]
    return result


def wake_dispatcher():
    try:
        from app.workers.tasks import dispatch
        dispatch.apply_async(retry=False)
    except Exception:
        # Durable DB outbox is picked up by worker beat even if Redis is temporarily unavailable.
        pass


def control_job(job_id: str, action: str) -> dict:
    with Session() as db:
        job = db.get(Job, job_id)
        if not job: raise LookupError('Job not found')
        if action == 'pause':
            if job.status in TERMINAL: raise ValueError('Job đã kết thúc / Job already finished')
            job.status = 'paused'
            for t in job.tasks:
                if t.status not in TERMINAL: t.status, t.control_version = 'paused', t.control_version + 1
        elif action == 'cancel':
            job.status = 'cancelled'
            for t in job.tasks:
                if t.status not in TERMINAL: t.status, t.control_version = 'cancelled', t.control_version + 1
        elif action == 'resume':
            if job.status != 'paused': raise ValueError('Job chưa tạm dừng / Job is not paused')
            job.status = 'queued'
            for t in job.tasks:
                if t.status == 'paused': t.status = 'queued'
        elif action == 'retry':
            from app.services.bundles import bundle_path
            bundle_path(job_id).unlink(missing_ok=True)
            job.status = 'queued'
            for t in job.tasks:
                if t.status == 'failed':
                    t.status, t.error, t.attempts = 'queued', None, 0
            update_job(db, job)
        else: raise ValueError('Unknown action')
        db.commit()
        result = serialize_job(job)
    wake_dispatcher()
    return result
