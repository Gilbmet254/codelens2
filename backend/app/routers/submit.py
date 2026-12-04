from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import PullRequest
from ..pipeline import run_review_pipeline
from ..validators import MAX_LINES, CodeTooLongError, check_code_length

router = APIRouter(prefix="/api/submit", tags=["submit"])

SUPPORTED_LANGUAGES = [
    "Python", "JavaScript", "TypeScript", "Java", "C", "C++", "C#",
    "Go", "Ruby", "PHP", "Swift", "Kotlin", "Rust",
]


class SubmitIn(BaseModel):
    code: str
    filename: str = "submitted.py"
    title: str = Field(default="Manual code submission")
    author: str = "you"
    language: str = "Python"


@router.get("/meta")
def submit_meta():
    return {"languages": SUPPORTED_LANGUAGES, "max_lines": MAX_LINES}


@router.post("")
def submit_code(payload: SubmitIn, db: Session = Depends(get_db)):
    """
    Lets someone paste their own code and run it through the real pipeline
    — the same one "Simulate PR" and the GitHub webhook use — rather than
    only ever reviewing the canned sample snippets.

    Only Python gets the full pipeline (pylint/bandit/rules engine + AI);
    every other supported language is reviewed by the AI layer alone, since
    the static tools and AST-based rules are Python-specific.
    """
    try:
        check_code_length(payload.code)
    except CodeTooLongError as e:
        raise HTTPException(400, str(e))

    language = payload.language if payload.language in SUPPORTED_LANGUAGES else "Python"
    count = db.query(PullRequest).filter(PullRequest.source == "manual").count()

    pr = PullRequest(
        external_id=f"#M{count + 1}",
        title=payload.title,
        author=payload.author,
        branch="manual-submission",
        base="main",
        filename=payload.filename,
        code=payload.code,
        files_changed=1,
        status="open",
        source="manual",
        language=language,
    )
    db.add(pr)
    db.commit()
    db.refresh(pr)

    summary = run_review_pipeline(db, pr)
    return {
        "pr_id": pr.id, "external_id": pr.external_id, "summary": summary,
        "static_analysis_ran": language == "Python",
    }
