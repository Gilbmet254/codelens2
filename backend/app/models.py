from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class PullRequest(Base):
    __tablename__ = "pull_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    external_id: Mapped[str] = mapped_column(String(32))          # "#1042"
    title: Mapped[str] = mapped_column(String(255))
    author: Mapped[str] = mapped_column(String(100))
    branch: Mapped[str] = mapped_column(String(200))
    base: Mapped[str] = mapped_column(String(100), default="main")
    language: Mapped[str] = mapped_column(String(50), default="Python")
    filename: Mapped[str] = mapped_column(String(255))
    code: Mapped[str] = mapped_column(Text)
    files_changed: Mapped[int] = mapped_column(Integer, default=1)

    status: Mapped[str] = mapped_column(String(20), default="open")      # open/merged/closed
    severity: Mapped[str] = mapped_column(String(20), default="clean")   # critical/warning/info/clean
    issues_count: Mapped[int] = mapped_column(Integer, default=0)
    blocked: Mapped[bool] = mapped_column(Boolean, default=False)
    auto_commented: Mapped[bool] = mapped_column(Boolean, default=False)
    review_duration_ms: Mapped[float] = mapped_column(Float, default=0.0)
    source: Mapped[str] = mapped_column(String(20), default="manual")    # webhook/simulate/manual

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    findings: Mapped[list["Finding"]] = relationship(
        back_populates="pull_request", cascade="all, delete-orphan"
    )


class Finding(Base):
    __tablename__ = "findings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pr_id: Mapped[int] = mapped_column(ForeignKey("pull_requests.id"))

    source: Mapped[str] = mapped_column(String(20))     # static_analysis / rule_engine / ai_review
    tool: Mapped[str] = mapped_column(String(100))
    severity: Mapped[str] = mapped_column(String(20))   # critical / warning / info
    line: Mapped[int] = mapped_column(Integer, default=1)
    message: Mapped[str] = mapped_column(Text)
    suggestion: Mapped[str] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(50), default="general")
    confidence: Mapped[float] = mapped_column(Float, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    pull_request: Mapped["PullRequest"] = relationship(back_populates="findings")


class Rule(Base):
    __tablename__ = "rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str] = mapped_column(Text, default="")
    pattern: Mapped[str] = mapped_column(Text, nullable=True)   # regex source, null for AST checks
    check_type: Mapped[str] = mapped_column(String(30), default="regex")
    # one of: regex, ast_function_length, ast_unused_imports
    category: Mapped[str] = mapped_column(String(30), default="custom")
    severity: Mapped[str] = mapped_column(String(20), default="info")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class Repo(Base):
    __tablename__ = "repos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    stars: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_analyzed: Mapped[datetime] = mapped_column(DateTime, nullable=True)


class Settings(Base):
    __tablename__ = "settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    confidence_threshold: Mapped[float] = mapped_column(Float, default=0.5)
    max_issues_per_pr: Mapped[int] = mapped_column(Integer, default=50)
    auto_comment: Mapped[bool] = mapped_column(Boolean, default=True)
    block_merge_on_critical: Mapped[bool] = mapped_column(Boolean, default=True)
    use_ai_review: Mapped[bool] = mapped_column(Boolean, default=True)
    slack_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    email_digest_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    github_webhook_secret: Mapped[str] = mapped_column(String(255), default="")


class WebhookEvent(Base):
    __tablename__ = "webhook_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_type: Mapped[str] = mapped_column(String(100))
    pr_external_id: Mapped[str] = mapped_column(String(32), nullable=True)
    pr_title: Mapped[str] = mapped_column(String(255), nullable=True)
    author: Mapped[str] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="processing")  # processing/completed/failed
    issues_found: Mapped[int] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
