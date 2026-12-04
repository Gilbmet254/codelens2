from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from .models import Repo, Rule, Settings

# Regex rules ported directly from the original CodeLens mockup — now they
# actually run against submitted code instead of being decorative JS objects.
_DEFAULT_RULES = [
    dict(name="Hardcoded Secrets", description="Detects hardcoded credentials in source code.",
         pattern=r"(password|secret|api_key)\s*=\s*['\"][^'\"]+['\"]", check_type="regex",
         category="security", severity="critical"),
    dict(name="SQL Injection Risk", description="Detects string concatenation in SQL queries.",
         pattern=r"(execute|query)\s*\(\s*['\"].*(\+|f['\"])", check_type="regex",
         category="security", severity="critical"),
    dict(name="Bare Except Clause", description="Catches empty except/pass blocks that silently swallow errors.",
         pattern=r"except\s*:\s*$", check_type="regex",
         category="best-practice", severity="warning"),
    dict(name="TODO / FIXME Comments", description="Tracks unfinished work markers left in code.",
         pattern=r"#\s*(TODO|FIXME|HACK|XXX)", check_type="regex",
         category="style", severity="info"),
    dict(name="Print Statement Left In", description="Flags stray print() debugging statements.",
         pattern=r"^\s*print\(", check_type="regex",
         category="style", severity="info"),
    dict(name="Max Function Length", description="Flags functions exceeding 50 lines.",
         pattern=None, check_type="ast_function_length",
         category="best-practice", severity="warning"),
    dict(name="Unused Imports", description="Import statements that are never referenced.",
         pattern=None, check_type="ast_unused_imports",
         category="style", severity="info"),
]

_DEFAULT_REPOS = [
    dict(name="acme-platform/backend", stars=234),
    dict(name="acme-platform/frontend", stars=189),
    dict(name="acme-platform/api-gateway", stars=67),
    dict(name="acme-platform/ml-service", stars=45),
]


def seed_defaults(db: Session) -> None:
    if db.query(Rule).count() == 0:
        for r in _DEFAULT_RULES:
            db.add(Rule(**r))
    if db.query(Repo).count() == 0:
        for r in _DEFAULT_REPOS:
            db.add(Repo(**r, last_analyzed=datetime.now(timezone.utc) - timedelta(hours=1)))
    if db.query(Settings).count() == 0:
        db.add(Settings(id=1))
    db.commit()


def get_settings(db: Session) -> Settings:
    settings = db.query(Settings).filter(Settings.id == 1).first()
    if settings is None:
        settings = Settings(id=1)
        db.add(settings)
        db.commit()
        db.refresh(settings)
    return settings
