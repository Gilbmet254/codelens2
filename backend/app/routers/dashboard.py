from collections import Counter
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Finding, PullRequest, WebhookEvent

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])

_CATEGORY_LABELS = {
    "security": "Security", "performance": "Performance", "style": "Style",
    "best-practice": "Best practice", "custom": "Custom", "logic": "Logic",
    "design": "Design", "readability": "Readability", "maintainability": "Maintainability",
    "general": "General",
}


def _buckets_for_range(range_key: str):
    now = datetime.now(timezone.utc)
    n, days_per = {"month": (4, 7), "quarter": (3, 30)}.get(range_key, (7, 1))
    buckets = []
    for i in range(n - 1, -1, -1):
        end = now - timedelta(days=i * days_per)
        start = end - timedelta(days=days_per)
        buckets.append((start, end))
    return buckets


def _bucket_label(range_key: str, idx: int, start: datetime) -> str:
    if range_key == "month":
        return f"Wk {idx + 1}"
    if range_key == "quarter":
        return start.strftime("%b")
    return start.strftime("%a")


@router.get("/summary")
def dashboard_summary(range: str = "week", db: Session = Depends(get_db)):
    all_prs = db.query(PullRequest).all()
    analyzed_prs = [p for p in all_prs if p.status != "pending_code"]
    all_findings = db.query(Finding).all()

    # ---- metric cards ----
    total_issues = len(all_findings)
    avg_review_s = (
        sum(p.review_duration_ms for p in analyzed_prs) / len(analyzed_prs) / 1000
        if analyzed_prs else 0
    )
    severity_totals = Counter(f.severity for f in all_findings)
    weighted = sum({"critical": 5, "warning": 2, "info": 0.5}.get(f.severity, 0) for f in all_findings)
    avg_weighted = weighted / len(analyzed_prs) if analyzed_prs else 0
    code_health = max(0, min(100, round(100 - avg_weighted * 4)))

    # ---- issues-over-time chart ----
    buckets = _buckets_for_range(range)
    labels, critical_series, warning_series, info_series = [], [], [], []
    for idx, (start, end) in enumerate(buckets):
        labels.append(_bucket_label(range, idx, start))
        bucket_findings = [f for f in all_findings if start <= f.created_at.replace(tzinfo=timezone.utc) < end]
        c = Counter(f.severity for f in bucket_findings)
        critical_series.append(c.get("critical", 0))
        warning_series.append(c.get("warning", 0))
        info_series.append(c.get("info", 0))

    # ---- category doughnut ----
    cat_counts = Counter(f.category for f in all_findings)
    doughnut = [
        {"label": _CATEGORY_LABELS.get(cat, cat.title()), "value": count}
        for cat, count in cat_counts.most_common(6)
    ]

    # ---- top issue types (by tool) ----
    tool_counts = Counter(f.tool for f in all_findings)
    top_issues = [{"name": tool, "count": count} for tool, count in tool_counts.most_common(5)]
    max_count = max((i["count"] for i in top_issues), default=1)
    for i in top_issues:
        i["pct"] = round(i["count"] / max_count * 100)

    # ---- language breakdown (honest: this system currently only analyzes Python) ----
    lang_counts = Counter(p.language for p in analyzed_prs)
    languages = [{"name": lang, "files": count} for lang, count in lang_counts.most_common()]
    max_lang = max((l["files"] for l in languages), default=1)
    for l in languages:
        l["pct"] = round(l["files"] / max_lang * 100)

    # ---- recent activity ----
    recent_events = db.query(WebhookEvent).order_by(WebhookEvent.created_at.desc()).limit(6).all()
    recent_activity = [
        {
            "text": f"Analyzed {e.pr_external_id}" if e.status == "completed" else f"Processing {e.pr_external_id}",
            "sub": f"{e.issues_found} issues found" if e.issues_found else "Clean pass",
            "time": e.created_at.isoformat(),
        }
        for e in recent_events
    ]

    return {
        "metrics": {
            "prs_reviewed": len(analyzed_prs),
            "issues_found": total_issues,
            "avg_review_seconds": round(avg_review_s, 2),
            "code_health": code_health,
        },
        "health_breakdown": {
            "critical": severity_totals.get("critical", 0),
            "warning": severity_totals.get("warning", 0),
            "info": severity_totals.get("info", 0),
            "formula": "100 - (avg weighted severity per PR \u00d7 4), weights: critical=5, warning=2, info=0.5",
        },
        "issues_over_time": {
            "labels": labels,
            "critical": critical_series,
            "warning": warning_series,
            "info": info_series,
        },
        "category_distribution": doughnut,
        "top_issue_types": top_issues,
        "languages": languages,
        "recent_activity": recent_activity,
    }
