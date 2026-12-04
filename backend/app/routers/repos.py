from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Repo

router = APIRouter(prefix="/api/repos", tags=["repos"])


class RepoPatch(BaseModel):
    active: Optional[bool] = None


def _out(r: Repo) -> dict:
    return {
        "id": r.id, "name": r.name, "stars": r.stars, "active": r.active,
        "last_analyzed": r.last_analyzed.isoformat() if r.last_analyzed else None,
    }


@router.get("")
def list_repos(db: Session = Depends(get_db)):
    return [_out(r) for r in db.query(Repo).order_by(Repo.id).all()]


@router.patch("/{repo_id}")
def patch_repo(repo_id: int, payload: RepoPatch, db: Session = Depends(get_db)):
    repo = db.get(Repo, repo_id)
    if not repo:
        raise HTTPException(404, "Repo not found")
    if payload.active is not None:
        repo.active = payload.active
    db.commit()
    return _out(repo)


@router.post("/sync")
def sync_repos(db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    repos = db.query(Repo).filter(Repo.active.is_(True)).all()
    for r in repos:
        r.last_analyzed = now
    db.commit()
    return [_out(r) for r in db.query(Repo).order_by(Repo.id).all()]
