import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.crud import seed_defaults
from app.database import Base, SessionLocal, engine
from app.routers import dashboard, issues, prs, repos, reports, rules, settings, submit, webhooks

Base.metadata.create_all(bind=engine)

app = FastAPI(title="CodeLens API", version="0.1.0")

# Configure allowed frontend origins through CORS_ORIGINS.
# Local development origins are included by default.
cors_origins = [
    origin.strip().rstrip("/")
    for origin in os.environ.get(
        "CORS_ORIGINS",
        "http://localhost:5500,http://127.0.0.1:5500"
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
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
