import csv
import io
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Finding

router = APIRouter(prefix="/api/issues", tags=["issues"])


def _trend_label(recent: int, previous: int) -> str:
    if previous == 0:
        return "new" if recent > 0 else "stable"
    pct = round((recent - previous) / previous * 100)
    if pct == 0:
        return "stable"
    return f"{'+' if pct > 0 else ''}{pct}%"


def _aggregate(db: Session) -> list[dict]:
    findings = db.query(Finding).all()
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=14)

    groups: dict[tuple, dict] = {}
    for f in findings:
        key = (f.tool, f.category, f.severity)
        g = groups.setdefault(key, {"occurrences": 0, "prs": set(), "recent": 0, "previous": 0})
        g["occurrences"] += 1
        g["prs"].add(f.pr_id)
        created = f.created_at.replace(tzinfo=timezone.utc) if f.created_at.tzinfo is None else f.created_at
        if created >= cutoff:
            g["recent"] += 1
        else:
            g["previous"] += 1

    rows = []
    for (tool, category, severity), g in groups.items():
        rows.append({
            "rule": tool, "category": category, "severity": severity,
            "occurrences": g["occurrences"], "prs": len(g["prs"]),
            "trend": _trend_label(g["recent"], g["previous"]),
        })
    rows.sort(key=lambda r: r["occurrences"], reverse=True)
    return rows


@router.get("")
def list_issues(db: Session = Depends(get_db)):
    return _aggregate(db)


@router.get("/patterns")
def recurring_patterns(db: Session = Depends(get_db)):
    rows = _aggregate(db)[:6]
    return [
        {"name": r["rule"], "count": r["occurrences"], "prs": r["prs"], "trend": r["trend"], "category": r["category"]}
        for r in rows
    ]


@router.get("/export")
def export_issues(db: Session = Depends(get_db)):
    rows = _aggregate(db)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Rule", "Category", "Severity", "Occurrences", "Affected PRs", "Trend"])
    for r in rows:
        writer.writerow([r["rule"], r["category"], r["severity"], r["occurrences"], r["prs"], r["trend"]])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=codelens-issues.csv"},
    )
