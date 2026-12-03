from celery import Celery
from app.config import config

celery = Celery('studio', broker=config.redis_url, backend=config.redis_url, include=['app.workers.tasks'])
celery.conf.update(
    task_track_started=True, task_acks_late=True, task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1, broker_connection_retry_on_startup=True,
    broker_transport_options={'visibility_timeout': 86400},
    beat_schedule={
        'dispatch': {'task': 'app.workers.tasks.dispatch', 'schedule': 5.0},
        'cleanup': {'task': 'app.workers.tasks.cleanup', 'schedule': 3600.0},
    }, timezone='UTC',
)
celery.conf.include = ['app.workers.tasks', 'app.workers.maintenance']
