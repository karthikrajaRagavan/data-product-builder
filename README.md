# Data Product Builder

An AI assistant that turns a business request ("TRIR per division per month for the safety team") into a governed
data product: a data contract, a dbt model, a preview with checks, a DEV build and one pull request for the data
product owner to approve. The assistant proposes; people approve every step; the app never merges.

Built with FastAPI, Google ADK (one agent, tools offered by state), dbt (DuckDB locally, Databricks SQL in the
cloud), React and TypeScript. It runs on a laptop with the bundled sample, or as a Databricks App.

## What it shows

- **A state machine around the agent.** Each request moves through fixed states. The agent is only offered the tools
  that are valid in the current state, and every approval goes through a single gate in code (right card, exact
  button, newest version, once per version). A typed "yes" in chat does not approve anything.
- **KPIs as data, not free SQL.** KPIs live in a library (ratio, aggregate, detail) and are compiled to SQL and
  checks, so the model never writes SQL into a data product.
- **Contracts first.** Every data product gets an ODCS 3.2.0 data contract and an ODPS 1.1.0 product descriptor,
  with lint, a breaking-change check and versioning.
- **Review stays in GitHub.** The app opens a branch and one pull request; reviewers merge. A reconciler follows the
  pull request and resumes outside steps after a restart.
- **Personal data is handled in code.** Columns tagged as personal data are hidden in previews.

```
 business user ── chat + cards ──▶ FastAPI ──▶ agent (ADK) ── tools by state ──▶ builder
                                      │                                            │
                                      │                         KPI library ─▶ contract (ODCS/ODPS) ─▶ dbt model
                                      ▼                                            │
                              requests, versions,                    preview (query only) ─▶ DEV build
                              approvals, audit log                                 │
                                                                     branch + one pull request ─▶ reviewers merge
```

## Status

| Phase | Goal | Status |
|---|---|---|
| 1 Foundation | Request state machine and storage, catalog pickers as the user, single-door actions, reconciler, React shell | Built |
| 2 Contract stage | Agent, collection, contract generation, edit loop, KPI library | Built |
| 3 Model + preview | dbt generation, query-only preview, checks | Built |
| 4 DEV + PR | Precheck, DEV build, branch, pull request | Built |
| 5 CI/CD | PR CI, PROD deploy, CODEOWNERS | Not built |
| 6 Hardening | Gateway limits, cost dashboards, cleanup | Not built |

## Sample data

The bundled sample is **synthetic**: workplace-safety data for a fictional manufacturer, Acme Industrial (five
divisions, 25 plants, 5,000 safety events). Every company, plant, person and number is made up by
`sample_data/generate_sample.py`. See `sample_data/dbt_acme/README.md`.

## The flow

```
pick tables (pickers or chat) → KPI (library or custom) → owner, purpose
 → contract card  (ODCS + ODPS, checks, diff vs the previous version)   Approve · Edit (max 3) · Decline (reason)
 → model card     (dbt SQL + YAML, preview rows from a query, checks; nothing stored)   Approve · Edit · Decline
 → DEV build of the gold table → branch dp/<id>-<n> → one pull request → receipt
reviewers merge in GitHub (the app never merges) → CI/CD to PROD (Phase 5)
```

## What's where

```
backend/app/
  states.py, db.py, store.py   request states and moves; requests, versions, approvals, claims, events
  gate.py                      the single door: right card, exact button words, newest version, once per version
  catalog.py                   Unity Catalog pickers as the signed-in user (local: sample_catalog.json)
  reconciler.py                resumes outside steps after a restart; abandons requests idle 14 days
  builder.py                   every step of the journey, in code: inputs, KPI, contract card, model card, deliver
  engine/kpi.py, kpi_library.yaml   KPIs as data (ratio, aggregate, detail) → SQL and checks; no free SQL
  engine/contract.py           ODCS 3.2.0 / ODPS 1.1.0, lint, breaking-change check, next version
  engine/dbt.py                project from main, compile, query-only preview, DEV build
  engine/repo.py               GitHub: branch, one commit, pull request (no merge)
  agent/                       one ADK agent: policy + per-turn facts, tools offered by state, skills for guidance
  chat.py                      the conversation (server-sent events), KPI library and data products routes
frontend/src/
  pages/                       Home (my requests), Workspace (steps · chat · data source/history), KPI library,
                               Data products
  components/chat/             conversation, cards (contract, model, receipt, question), agent-steps toggle
```

## Configuration

Everything is an environment variable; nothing secret is in the code.

| Variable | Default | What it does |
|---|---|---|
| `DATABASE_URL` | unset → in-memory SQLite | Where requests and the audit log live. Set it to switch to Postgres or Lakebase: `postgresql+psycopg://user@host:5432/db`. Nothing else changes. |
| `GITHUB_REPO` | unset → no agent | The dbt repo, `owner/name`. |
| `GITHUB_TOKEN` | the `gh` CLI login (laptop only) | Token that can push branches and open PRs. On Databricks, a secret. |
| `SERVING_ENDPOINT` | unset → Gemini (laptop only) | The model: any Databricks chat endpoint, for example `databricks-qwen35-122b-a10b`. |
| `PLATFORM` | `local` | `databricks` reads the signed-in user from the app's headers. |
| `CATALOG_SOURCE` | `sample` | `databricks` reads Unity Catalog as the user. |
| `DBT_TARGET` | `local` | `local` previews on DuckDB; `databricks` previews and builds on the SQL warehouse. |
| `WAREHOUSE_ID` | | SQL warehouse for `databricks`. |
| `UC_CATALOG` | `acme_demo` | Catalog for the DEV gold tables. |
| `DEV_USER` | | Who you are on a laptop. |
| `ORG_NAME` | `Acme` | The organization shown in the header and title. |
| `RECONCILE_EVERY` | `60` | Seconds between checks of open review requests on GitHub (merged → Approved, closed → Not approved). The page also checks when a waiting request is opened. 0 turns the loop off. |

In memory means everything is gone on restart. On a laptop, `DATABASE_URL=sqlite:////<path>/backend/.local/v5.db` keeps chats across restarts (`.local/` is git-ignored). For a pilot, point `DATABASE_URL` at Lakebase
or the team's Postgres.

## Run locally

```
cd backend && python3.11 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt     # once
cd frontend && npm install && npm run build                                                # once, and after UI changes
cd backend && GITHUB_REPO=owner/dbt-projects SERVING_ENDPOINT=databricks-qwen35-122b-a10b \
  DATABRICKS_CONFIG_PROFILE=<profile> DEV_USER=you@example.com \
  .venv/bin/uvicorn app.main:create_app --factory --port 8015                              # http://localhost:8015
```
For UI work with hot reload: `cd frontend && npm run dev` (proxies `/api` to 8015). The first request takes a minute or
two longer: it downloads the dbt project and builds the local preview data.

## Tests

```
cd backend && .venv/bin/python -m pytest -q              # 146 tests (fake GitHub, local dbt on DuckDB)
cd frontend && npm test && npm run build                 # 30 tests, type check, build
cd frontend && npm run e2e                               # steps through the running app in Chrome
```
`npm run e2e` needs the server running with the agent configured. It creates a request, chats, edits and approves
the contract, checks the model preview, declines with a reason, and opens every page. It fails on any page error or
blank screen.

What was run on this version (2026-12-16): the backend tests (146 passed), the frontend tests (30 passed) and the
production build. Not re-run on this version: the browser end-to-end script, the live agent scenarios below, and the
Databricks deployment in `deploy/`.

Agent scenarios, run against a real model and repository on 2026-12-05, with an earlier sample dataset:

| Scenario | Result |
|---|---|
| LTIFR to a pull request | Pass: PR raised, DEV table built |
| Near-miss ratio, preview | Pass: all checks |
| Custom totals (incidents, days lost) | Pass |
| Edit the owner, then approve | Pass: card v2, then the model card |
| Decline with a reason | Pass: declined, product released |
| Typed "yes" on a card | Pass: refused, asks for the button |
| Detail list with personal data | Pass: `reported_by` hidden in the preview |
| KPI whose table doesn't exist | Pass in 2 of 3 runs: says so plainly. In the third it went on to offer a custom KPI |

## Deploying as a Databricks App

`deploy/` holds the app settings, a bundle definition and a step-by-step setup guide (`deploy/README.md`,
`deploy/QUICK-STEPS.md`). The app's Setup screen adds the starter dbt project to your repository and loads the
sample data.

## Not yet

- Postgres/Lakebase: the store is written for it, but only SQLite has been tested.
- Phase 5 (CI/CD, CODEOWNERS) and Phase 6 (hardening).
- Repeatable evals (3 runs per scenario, pass only if all 3 pass).

## License

MIT. See [LICENSE](LICENSE).
