from datetime import timedelta

from celery import Celery
from celery.signals import worker_ready
from sqlalchemy import select, update

from app.core.config import get_settings
from app.core.database import now, transaction
from app.models import Job, PublicCheck
from app.services.scheduling import schedule_due
from app.services.billing import lock_budgets
from app.services.credits import sync_due
from app.services.pricing import refresh_rates
from app.services.retention import sweep
from app.services.work import ACTIVE, public_crawl, tick

celery = Celery("signalbase", broker=get_settings().redis_url)
celery.conf.update(task_ignore_result=True, task_acks_late=True, worker_prefetch_multiplier=1,
                   broker_connection_retry_on_startup=True, task_serializer="json", accept_content=["json"],
                   beat_schedule={"dispatch": {"task": "dispatch", "schedule": 5.0},
                                  "monitor": {"task": "monitor", "schedule": 60.0},
                                  "commercial": {"task": "commercial", "schedule": 300.0},
                                  "exchange-rates": {"task": "exchange-rates", "schedule": 3600.0},
                                  "retention": {"task": "retention", "schedule": 86400.0}})


@celery.task(name="execute_job")
def execute_job(job_id):
    tick(job_id)


@celery.task(name="execute_public")
def execute_public(check_id):
    public_crawl(check_id)


@celery.task(name="dispatch")
def dispatch():
    with transaction() as db:
        ids = list(db.scalars(select(Job.id).where(Job.status.in_(ACTIVE), Job.next_at <= now(),
            (Job.lease_until.is_(None) | (Job.lease_until < now()))).order_by(Job.next_at).limit(30)))
        db.execute(update(PublicCheck).where(PublicCheck.status == "running",
                   PublicCheck.updated_at < now() - timedelta(minutes=12), PublicCheck.expires_at > now())
                   .values(status="queued"))
        checks = list(db.scalars(select(PublicCheck.id).where(PublicCheck.status == "queued",
                                    PublicCheck.expires_at > now()).limit(10)))
    for job_id in ids:
        execute_job.delay(job_id)
    for check_id in checks:
        execute_public.delay(check_id)


@celery.task(name="monitor")
def monitor():
    schedule_due()


@celery.task(name="retention")
def retention():
    sweep()


@celery.task(name="commercial")
def sync_commercial():
    with transaction() as db:
        lock_budgets(db)
        sync_due(db)


@celery.task(name="exchange-rates")
def sync_exchange_rates():
    try:
        refresh_rates(lock_budgets)
    except Exception:
        import logging
        logging.getLogger(__name__).warning("Exchange-rate refresh unavailable. Existing rates retained.")


@worker_ready.connect
def seed_exchange_rates(**kwargs):
    if get_settings().exchange_rate_provider == "frankfurter":
        sync_exchange_rates.delay()


def enqueue(job_id, public=False):
    if get_settings().queue_mode == "inline":
        if public:
            public_crawl(job_id)
            return
        # Development mode executes immediate work and simulates the polling cadence
        # without starting Redis. A detached process is unnecessary for normal tests.
        tick(job_id)
        for _ in range(1000):
            with transaction() as db:
                job = db.get(Job, job_id)
                if not job or job.status != "waiting" or job.next_at > now() + timedelta(seconds=1):
                    break
            tick(job_id)
