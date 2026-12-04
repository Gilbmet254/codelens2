# CodeLens

An AI-powered code review dashboard. The frontend is the UI you designed;
the backend is a real FastAPI service that persists data and actually runs
pylint, bandit, a regex/AST rules engine, and an optional Claude review
layer against submitted code — nothing in the UI is backed by `Math.random()`
anymore.

## What changed from the original mockup

- **Every mock JS array is gone.** `PR_DATA`, `RULES_DATA`, `ISSUES_DATA`, `REPOS_DATA` etc.
  are now real database tables, served through a FastAPI backend.
- **"Simulate PR" runs a real review.** It picks a sample snippet, runs it through
  pylint + bandit + the rules engine (+ Claude, if `ANTHROPIC_API_KEY` is set),
  and shows you the genuine findings — not a random number.
- **The Rules Engine tab is real.** Toggling a rule on/off, or adding a custom
  regex rule, actually changes what the next review flags. "Max Function Length"
  and "Unused Imports" (which had `pattern: null` in the mockup — i.e. were never
  implemented) are now genuine AST-based checks.
- **Settings have real effects:** the confidence slider filters AI findings,
  "block merge on critical" actually blocks the Merge button, "auto-comment"
  actually sets the PR's auto-commented state.
- **New: Reports tab.** PR-level reports (full finding breakdown, exportable
  as PDF/CSV) and team-level reports (aggregated metrics, top contributors,
  top issue types, by week/month/quarter — also exportable).
- **A real (optional) GitHub webhook receiver** at `/api/webhooks/github`,
  with HMAC signature verification against the secret you set in Settings.

## Project structure

```
codelens/
├── backend/
│   ├── main.py
│   ├── requirements.txt
│   ├── codelens.db           # created on first run (SQLite)
│   └── app/
│       ├── database.py       # SQLAlchemy engine/session
│       ├── models.py         # PullRequest, Finding, Rule, Repo, Settings, WebhookEvent
│       ├── crud.py           # settings accessor + default-data seeding
│       ├── static_analysis.py# pylint + bandit
│       ├── rules_engine.py   # regex rules + 2 real AST checks
│       ├── ai_review.py      # Claude review layer, with confidence scoring
│       ├── aggregator.py     # merge + rank + summarize
│       ├── pipeline.py       # orchestrates all of the above, applies settings
│       ├── sample_data.py    # snippets used by "Simulate PR"
│       ├── reports_generator.py  # PDF/CSV generation (fpdf2)
│       └── routers/
│           ├── prs.py        # list/detail/post-review/merge
│           ├── rules.py      # rules CRUD
│           ├── repos.py      # repo list/toggle/sync
│           ├── settings.py   # get/patch settings
│           ├── webhooks.py   # simulate + real GitHub receiver + logs
│           ├── dashboard.py  # metrics + chart data
│           ├── issues.py     # aggregated issue table + patterns + CSV export
│           └── reports.py    # PR-level and team-level reports, PDF/CSV export
└── frontend/
    ├── index.html             # same visual design, + new Reports tab
    └── app.js                 # every interaction wired to the API above
```

## Running it

### Backend

```bash
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# optional — without it, AI findings are simply empty; everything else still works
export ANTHROPIC_API_KEY=your-key-here

uvicorn main:app --reload
# API at http://localhost:8000, interactive docs at http://localhost:8000/docs
```

The SQLite database (`codelens.db`) and its tables are created automatically
on first run, seeded with the same default rules and repos as the original
mockup — except the rules now have real regex patterns that actually execute.

### Frontend

```bash
cd frontend
python -m http.server 5500
# open http://localhost:5500
```

Click **Simulate PR** a few times to populate the dashboard with real data —
everything (charts, PR list, issue table, reports) is empty until there's
something in the database to show.

## Using the real GitHub webhook

Point a GitHub webhook (content type `application/json`, events: Pull
requests) at `http://your-host:8000/api/webhooks/github`, and set the same
secret in Settings → GitHub Integration.

GitHub's payload doesn't include file contents, so to get a full analysis
the request needs a `code` and `filename` field alongside the standard
payload (a thin custom extension — see `routers/webhooks.py` for the exact
shape). Without it, the PR is recorded but left in `pending_code` status.
Wiring up the GitHub Contents/Diff API to fetch real file contents
automatically is a natural next step — worth a mention in your report's
"Future Work" section.

## Extending this for your report

- **Rules engine + AST checks** (`rules_engine.py`) is a good centerpiece for
  Chapter 5 (Implementation) — it's the one part of the system that is fully
  your own algorithm, not a wrapper around pylint/bandit/an LLM.
- **`aggregator.py` and `pipeline.py`** are the cleanest functions to unit
  test for Chapter 6 (pure functions, no I/O for the aggregator).
- **Reports** give you a natural way to generate the precision/recall
  evaluation data your proposal's Chapter 6 calls for: run Simulate PR
  against a batch of known-buggy snippets, export the team report, and
  compare flagged issues against what you know is actually wrong with each sample.
