import time

from sqlalchemy.orm import Session

from . import aggregator, ai_review, rules_engine, static_analysis
from .crud import get_settings
from .models import Finding, PullRequest, Rule


def run_review_pipeline(db: Session, pr: PullRequest) -> dict:
    """
    The full pipeline: static analysis + rules engine + AI review (gated by
    settings) -> aggregate/rank -> persist -> update the PR's rollup fields.
    Returns the summary dict so callers (webhook endpoints) can report it
    immediately without a second query.
    """
    t0 = time.time()
    settings = get_settings(db)
    active_rules = db.query(Rule).filter(Rule.active.is_(True)).all()

    findings = []
    # pylint/bandit/the AST rule checks all parse Python syntax specifically,
    # so they only run for Python submissions. Every other language still
    # gets a real review from the AI layer, which just needs text + a
    # language name rather than a language-specific parser.
    if pr.language == "Python":
        findings += static_analysis.analyze(pr.code, pr.filename)
        findings += rules_engine.analyze(active_rules, pr.code, pr.filename)

    if settings.use_ai_review:
        ai_findings = ai_review.analyze(pr.code, pr.filename, pr.language)
        findings += [f for f in ai_findings if (f.get("confidence") or 1.0) >= settings.confidence_threshold]

    findings = aggregator.aggregate(findings)[: settings.max_issues_per_pr]

    for f in findings:
        db.add(Finding(pr_id=pr.id, **f))

    summary = aggregator.summarize(findings)
    pr.issues_count = summary["total"]
    pr.severity = summary["top_severity"]
    pr.blocked = bool(settings.block_merge_on_critical and summary["critical"] > 0)
    pr.auto_commented = bool(settings.auto_comment)
    pr.review_duration_ms = (time.time() - t0) * 1000

    db.commit()
    db.refresh(pr)
    return summary
