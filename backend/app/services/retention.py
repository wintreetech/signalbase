from datetime import timedelta

from sqlalchemy import delete, null, select, update

from app.core.config import get_settings
from app.core.database import now, transaction
from app.models import AccountToken, Estimate, Invitation, Job, PublicCheck, RateBucket, Share, Usage, UserSession


def sweep():
    stamp = now()
    expired = stamp - timedelta(days=get_settings().data_retention_days)
    with transaction() as db:
        for model in (AccountToken, Invitation, PublicCheck, Share, UserSession):
            db.execute(delete(model).where(model.expires_at < stamp))
        db.execute(delete(RateBucket).where(RateBucket.expires_at < stamp - timedelta(days=1)))
        db.execute(delete(Estimate).where(Estimate.expires_at < stamp - timedelta(days=1),
                   ~Estimate.id.in_(select(Job.estimate_id).where(Job.estimate_id.is_not(None)))))
        db.execute(update(Usage).where(Usage.updated_at < expired, Usage.status.in_(("complete", "failed", "released")),
                                      Usage.raw.is_not(None)).values(raw=null()))
