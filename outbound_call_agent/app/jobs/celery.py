from celery import Celery

celery = Celery(
    "jobs",
    broker="redis://localhost:6379/0",
    backend="redis://localhost:6379/0"
)

# Tell Celery where to find tasks
celery.autodiscover_tasks(['app.jobs'])

# Configure worker to process only one task at a time
celery.conf.worker_concurrency = 1
celery.conf.worker_prefetch_multiplier = 1

# Use solo pool to avoid DNS issues with fork on macOS
# Alternative: Use --pool=solo when starting worker
celery.conf.worker_pool = 'solo'

celery.conf.beat_schedule = {
    "call-customers-every-1-minute": {
        "task": "app.jobs.tasks.start_outbound_calls",
        "schedule": 60.0,
    },
}
celery.conf.timezone = "UTC"


# Usage:
# celery -A app.jobs.celery worker --beat --loglevel=info --pool=solo
# or just:
# celery -A app.jobs.celery worker --beat --loglevel=info
# (pool=solo is configured in code above)
