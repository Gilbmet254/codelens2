from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.crud import seed_defaults
from app.database import Base, SessionLocal, engine
from app.routers import dashboard, issues, prs, repos, reports, rules, settings, submit, webhooks

Base.metadata.create_all(bind=engine)

app = FastAPI(title="CodeLens API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in (prs.router, rules.router, repos.router, settings.router,
               webhooks.router, dashboard.router, issues.router, reports.router, submit.router):
    app.include_router(router)


@app.on_event("startup")
def startup() -> None:
    db = SessionLocal()
    try:
        seed_defaults(db)
    finally:
        db.close()


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


# Run with: uvicorn main:app --reload
