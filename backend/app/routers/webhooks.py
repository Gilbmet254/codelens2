import hashlib
import hmac
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from .. import sample_data
from ..crud import get_settings
from ..database import get_db
from ..models import PullRequest, WebhookEvent
from ..pipeline import run_review_pipeline
from ..validators import CodeTooLongError, check_code_length

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


def _event_out(e: WebhookEvent) -> dict:
    return {
        "id": e.id, "event_type": e.event_type, "pr_external_id": e.pr_external_id,
        "pr_title": e.pr_title, "author": e.author, "status": e.status,
        "issues_found": e.issues_found, "created_at": e.created_at.isoformat(),
    }


@router.get("/logs")
def list_logs(limit: int = 50, db: Session = Depends(get_db)):
    events = db.query(WebhookEvent).order_by(WebhookEvent.created_at.desc()).limit(limit).all()
    return [_event_out(e) for e in events]


@router.post("/simulate")
def simulate_webhook(db: Session = Depends(get_db)):
    """
    Generates a synthetic incoming PR and runs it through the REAL pipeline
    (pylint/bandit/rules engine, plus AI review if a key is configured) —
    unlike the original mockup, the issue counts here are genuine analysis
    output, not Math.random().
    """
    data = sample_data.random_sample()

    event = WebhookEvent(
        event_type="pull_request.opened", pr_external_id=data["external_id"],
        pr_title=data["title"], author=data["author"], status="processing",
    )
    db.add(event)
    db.commit()
    db.refresh(event)

    pr = PullRequest(
        external_id=data["external_id"], title=data["title"], author=data["author"],
        branch=data["branch"], base=data["base"], filename=data["filename"], code=data["code"],
        files_changed=data["files_changed"], status="open", source="simulate",
    )
    db.add(pr)
    db.commit()
    db.refresh(pr)

    summary = run_review_pipeline(db, pr)

    event.status = "completed"
    event.issues_found = summary["total"]
    db.commit()

    return {"event": _event_out(event), "pr_id": pr.id, "summary": summary}


@router.post("/github")
async def github_webhook(
    request: Request,
    db: Session = Depends(get_db),
    x_github_event: Optional[str] = Header(default=None),
    x_hub_signature_256: Optional[str] = Header(default=None),
):
    """
    Real GitHub webhook receiver. Verifies the HMAC signature against the
    stored secret, then handles pull_request events.

    GitHub's payload doesn't include the actual file contents, so to keep
    this runnable without also standing up GitHub API diff-fetching, the
    caller is expected to include the code under a top-level "code" /
    "filename" field (a thin custom extension on top of the standard
    payload) for a full analysis. Without it, the PR is recorded but left
    unanalyzed with status 'pending_code'.
    """
    body = await request.body()
    settings = get_settings(db)

    if settings.github_webhook_secret:
        if not x_hub_signature_256:
            raise HTTPException(401, "Missing signature")
        expected = "sha256=" + hmac.new(
            settings.github_webhook_secret.encode(), body, hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(expected, x_hub_signature_256):
            raise HTTPException(401, "Invalid signature")

    payload = await request.json()

    if x_github_event != "pull_request":
        return {"ignored": True, "reason": f"event type '{x_github_event}' not handled"}

    pr_payload = payload.get("pull_request", {})
    action = payload.get("action", "opened")

    event = WebhookEvent(
        event_type=f"pull_request.{action}",
        pr_external_id=f"#{payload.get('number')}",
        pr_title=pr_payload.get("title", ""),
        author=(pr_payload.get("user") or {}).get("login", "unknown"),
        status="processing",
    )
    db.add(event)
    db.commit()
    db.refresh(event)

    code = payload.get("code")
    filename = payload.get("filename", "submitted.py")

    if code:
        try:
            check_code_length(code)
        except CodeTooLongError as e:
            event.status = "failed"
            db.commit()
            raise HTTPException(400, str(e))

    pr = PullRequest(
        external_id=f"#{payload.get('number')}",
        title=pr_payload.get("title", "Untitled PR"),
        author=(pr_payload.get("user") or {}).get("login", "unknown"),
        branch=(pr_payload.get("head") or {}).get("ref", "unknown"),
        base=(pr_payload.get("base") or {}).get("ref", "main"),
        filename=filename, code=code or "", files_changed=pr_payload.get("changed_files", 1),
        status="pending_code" if not code else "open", source="webhook",
    )
    db.add(pr)
    db.commit()
    db.refresh(pr)

    if code:
        summary = run_review_pipeline(db, pr)
        event.status = "completed"
        event.issues_found = summary["total"]
    else:
        event.status = "completed"
        event.issues_found = 0
    db.commit()

    return {"event": _event_out(event), "pr_id": pr.id}
