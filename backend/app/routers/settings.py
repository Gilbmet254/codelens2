from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..crud import get_settings
from ..database import get_db

router = APIRouter(prefix="/api/settings", tags=["settings"])


class SettingsPatch(BaseModel):
    confidence_threshold: Optional[float] = None
    max_issues_per_pr: Optional[int] = None
    auto_comment: Optional[bool] = None
    block_merge_on_critical: Optional[bool] = None
    use_ai_review: Optional[bool] = None
    slack_enabled: Optional[bool] = None
    email_digest_enabled: Optional[bool] = None
    github_webhook_secret: Optional[str] = None


def _out(s) -> dict:
    return {
        "confidence_threshold": s.confidence_threshold,
        "max_issues_per_pr": s.max_issues_per_pr,
        "auto_comment": s.auto_comment,
        "block_merge_on_critical": s.block_merge_on_critical,
        "use_ai_review": s.use_ai_review,
        "slack_enabled": s.slack_enabled,
        "email_digest_enabled": s.email_digest_enabled,
        "github_webhook_secret": s.github_webhook_secret,
        "ai_review_available": __import__("os").environ.get("ANTHROPIC_API_KEY") is not None,
    }


@router.get("")
def read_settings(db: Session = Depends(get_db)):
    return _out(get_settings(db))


@router.patch("")
def update_settings(payload: SettingsPatch, db: Session = Depends(get_db)):
    settings = get_settings(db)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(settings, field, value)
    db.commit()
    return _out(settings)
