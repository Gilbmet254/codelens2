from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Rule

router = APIRouter(prefix="/api/rules", tags=["rules"])


class RuleIn(BaseModel):
    name: str
    description: str = ""
    pattern: Optional[str] = None
    category: str = "custom"
    severity: str = "info"


class RulePatch(BaseModel):
    active: Optional[bool] = None


def _out(r: Rule) -> dict:
    return {
        "id": r.id, "name": r.name, "description": r.description, "pattern": r.pattern,
        "check_type": r.check_type, "category": r.category, "severity": r.severity, "active": r.active,
    }


@router.get("")
def list_rules(category: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(Rule)
    if category and category != "all":
        query = query.filter(Rule.category == category)
    return [_out(r) for r in query.order_by(Rule.id).all()]


@router.post("")
def create_rule(payload: RuleIn, db: Session = Depends(get_db)):
    rule = Rule(
        name=payload.name, description=payload.description, pattern=payload.pattern,
        check_type="regex", category=payload.category, severity=payload.severity, active=True,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return _out(rule)


@router.patch("/{rule_id}")
def patch_rule(rule_id: int, payload: RulePatch, db: Session = Depends(get_db)):
    rule = db.get(Rule, rule_id)
    if not rule:
        raise HTTPException(404, "Rule not found")
    if payload.active is not None:
        rule.active = payload.active
    db.commit()
    return _out(rule)
