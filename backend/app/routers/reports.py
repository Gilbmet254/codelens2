from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from .. import reports_generator
from ..database import get_db
from ..models import Finding, PullRequest
from .issues import _aggregate

router = APIRouter(prefix="/api/reports", tags=["reports"])

_RANGE_DAYS = {"week": 7, "month": 30, "quarter": 90}
_RANGE_LABEL = {"week": "Last 7 days", "month": "Last 30 days", "quarter": "Last 90 days"}


def _range_window(range_key: str):
    days = _RANGE_DAYS.get(range_key, 7)
    now = datetime.now(timezone.utc)
    return now - timedelta(days=days), now


# ---------- PR-level ----------

def _build_pr_report(db: Session, pr_id: int):
    pr = db.get(PullRequest, pr_id)
    if not pr:
        raise HTTPException(404, "Pull request not found")
    findings = db.query(Finding).filter(Finding.pr_id == pr_id).all()
    return pr, findings


@router.get("/pr/{pr_id}")
def pr_report(pr_id: int, db: Session = Depends(get_db)):
    pr, findings = _build_pr_report(db, pr_id)
    return {
        "pr": {
            "external_id": pr.external_id, "title": pr.title, "author": pr.author,
            "branch": pr.branch, "base": pr.base, "status": pr.status, "severity": pr.severity,
            "issues_count": pr.issues_count, "blocked": pr.blocked,
            "review_duration_ms": pr.review_duration_ms, "created_at": pr.created_at.isoformat(),
        },
        "findings": [
            {"line": f.line, "severity": f.severity, "source": f.source, "tool": f.tool,
             "category": f.category, "message": f.message, "suggestion": f.suggestion}
            for f in findings
        ],
    }


@router.get("/pr/{pr_id}/export")
def pr_report_export(pr_id: int, format: str = Query("pdf", pattern="^(pdf|csv)$"), db: Session = Depends(get_db)):
    pr, findings = _build_pr_report(db, pr_id)
    if format == "csv":
        content = reports_generator.pr_report_csv(pr, findings)
        media, ext = "text/csv", "csv"
    else:
        content = reports_generator.pr_report_pdf(pr, findings)
        media, ext = "application/pdf", "pdf"
    filename = f"codelens-{pr.external_id.strip('#')}-report.{ext}"
    return StreamingResponse(
        iter([content]), media_type=media,
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# ---------- Team-level ----------

def _build_team_report(db: Session, range_key: str) -> dict:
    start, _ = _range_window(range_key)
    prs = db.query(PullRequest).filter(PullRequest.created_at >= start).all()
    analyzed = [p for p in prs if p.status != "pending_code"]
    findings = db.query(Finding).filter(Finding.created_at >= start).all()

    by_author = {}
    for p in analyzed:
        by_author.setdefault(p.author, {"prs": 0, "issues": 0})
        by_author[p.author]["prs"] += 1
        by_author[p.author]["issues"] += p.issues_count
    top_contributors = sorted(
        [{"author": a, **v} for a, v in by_author.items()], key=lambda r: r["prs"], reverse=True
    )[:5]

    severity_counts = {"critical": 0, "warning": 0, "info": 0}
    for f in findings:
        if f.severity in severity_counts:
            severity_counts[f.severity] += 1

    clean_prs = len([p for p in analyzed if p.severity == "clean"])

    return {
        "range_label": _RANGE_LABEL.get(range_key, range_key),
        "metrics": {
            "PRs reviewed": len(analyzed),
            "Total issues found": len(findings),
            "Critical issues": severity_counts["critical"],
            "Warning issues": severity_counts["warning"],
            "Info issues": severity_counts["info"],
            "Clean PRs (no issues)": clean_prs,
            "PRs blocked on critical findings": len([p for p in analyzed if p.blocked]),
        },
        "top_contributors": top_contributors,
        "issue_types": _aggregate(db)[:15],
    }


@router.get("/team")
def team_report(range: str = "week", db: Session = Depends(get_db)):
    return _build_team_report(db, range)


@router.get("/team/export")
def team_report_export(range: str = "week", format: str = Query("pdf", pattern="^(pdf|csv)$"), db: Session = Depends(get_db)):
    data = _build_team_report(db, range)
    if format == "csv":
        content = reports_generator.team_report_csv(data)
        media, ext = "text/csv", "csv"
    else:
        content = reports_generator.team_report_pdf(data)
        media, ext = "application/pdf", "pdf"
    return StreamingResponse(
        iter([content]), media_type=media,
        headers={"Content-Disposition": f"attachment; filename=codelens-team-report-{range}.{ext}"},
    )
