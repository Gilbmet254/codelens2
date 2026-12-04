from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Finding, PullRequest

router = APIRouter(prefix="/api/prs", tags=["pull-requests"])


def _pr_summary(pr: PullRequest) -> dict:
    return {
        "id": pr.id,
        "external_id": pr.external_id,
        "title": pr.title,
        "author": pr.author,
        "branch": pr.branch,
        "base": pr.base,
        "language": pr.language,
        "files_changed": pr.files_changed,
        "status": pr.status,
        "severity": pr.severity,
        "issues_count": pr.issues_count,
        "blocked": pr.blocked,
        "auto_commented": pr.auto_commented,
        "review_duration_ms": pr.review_duration_ms,
        "created_at": pr.created_at.isoformat(),
    }


def _finding_out(f: Finding) -> dict:
    return {
        "id": f.id, "source": f.source, "tool": f.tool, "severity": f.severity,
        "line": f.line, "message": f.message, "suggestion": f.suggestion,
        "category": f.category, "confidence": f.confidence,
    }


@router.get("")
def list_prs(
    search: Optional[str] = None,
    severity: Optional[str] = None,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
):
    query = db.query(PullRequest)
    if severity and severity != "all":
        query = query.filter(PullRequest.severity == severity)
    if status and status != "all":
        query = query.filter(PullRequest.status == status)

    prs = query.order_by(PullRequest.created_at.desc()).all()

    if search:
        s = search.lower()
        prs = [p for p in prs if s in p.title.lower() or s in p.author.lower() or s in p.branch.lower()]

    return [_pr_summary(p) for p in prs]


@router.get("/{pr_id}")
def get_pr(pr_id: int, db: Session = Depends(get_db)):
    pr = db.get(PullRequest, pr_id)
    if not pr:
        raise HTTPException(404, "Pull request not found")
    findings = db.query(Finding).filter(Finding.pr_id == pr_id).all()
    return {**_pr_summary(pr), "code": pr.code, "filename": pr.filename, "findings": [_finding_out(f) for f in findings]}


@router.post("/{pr_id}/post-review")
def post_review(pr_id: int, db: Session = Depends(get_db)):
    pr = db.get(PullRequest, pr_id)
    if not pr:
        raise HTTPException(404, "Pull request not found")
    pr.auto_commented = True
    db.commit()
    return _pr_summary(pr)


@router.post("/{pr_id}/merge")
def merge_pr(pr_id: int, db: Session = Depends(get_db)):
    pr = db.get(PullRequest, pr_id)
    if not pr:
        raise HTTPException(404, "Pull request not found")
    if pr.blocked:
        raise HTTPException(409, "PR is blocked due to critical findings — resolve them first.")
    pr.status = "merged"
    db.commit()
    return _pr_summary(pr)
