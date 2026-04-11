from celery import Celery

from .config import settings

# initialize Celery with broker/backend configured via settings
celery_app = Celery(
    settings.APP_NAME,
    broker=settings.CELERY_BROKER_URL or settings.REDIS_URL,
    backend=settings.CELERY_RESULT_BACKEND or settings.REDIS_URL,
)

# autodiscover task modules under our package
celery_app.autodiscover_tasks(["app.tasks"])

# enable eager mode when running tests or when explicitly requested
celery_app.conf.task_always_eager = settings.CELERY_TASK_ALWAYS_EAGER
