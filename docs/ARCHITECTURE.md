# CLOSEOUT — Architecture

CLOSEOUT is a two-service, self-hosted full-stack PWA plus a shared database.

```
┌────────────────────┐        same-origin proxy        ┌────────────────────────┐
│  apps/web           │  ───────────────────────────▶  │  services/worker        │
│  Next.js 14 (React) │   /api/* rewrite → worker:8000  │  FastAPI (Python 3.11)  │
│  PWA, App Router    │  ◀───────────────────────────   │  engines · adapters ·   │
└────────────────────┘        JSON + SSE                │  sandbox · queue · auth │
                                                        └───────────┬────────────┘
                                                                    │ SQLAlchemy
                                                        ┌───────────▼────────────┐
                                                        │ PostgreSQL (prod)       │
                                                        │ SQLite (local single)   │
                                                        └─────────────────────────┘
```

## Why this shape

- **The worker owns everything hard**: the database, migrations, analysis
  engines, scoring, GitHub/AI adapters, the import pipeline, the sandbox, the
  job queue, and auth. It is fully testable with `pytest` against SQLite.
- **The web app is a same-origin BFF/PWA**: the browser only ever talks to the
  Next.js origin, which proxies `/api/*` to the worker. This keeps cookies,
  CSRF, and CSP simple, and never exposes the worker directly.
- **Strictly typed contracts**: Pydantic schemas on the worker; the OpenAPI
  schema at `/openapi.json` is the source of truth; the web app mirrors it in
  `src/lib/types.ts` and calls it through one typed client (`src/lib/api.ts`).

## The engines (deterministic core)

Everything that produces a judgment is a pure, unit-tested function. No score or
classification is invented by a model.

| Engine | File | Responsibility |
| --- | --- | --- |
| Analysis | `app/engines/analysis.py` | Inspect a repo directory → languages, frameworks, build systems, tests, CI, docs, security signals, honesty signals, fingerprints. |
| Scoring | `app/engines/scoring.py` | 11 dimensions (0–100) from weighted, documented signals; records every component for the "Why this score?" drawer. |
| Family detection | `app/engines/family.py` | Group repositories by name + dependency overlap + folder structure + README similarity + shared file hashes (union-find); attaches evidence to every link. |
| Claims | `app/engines/claims.py` | Classify each documented claim vs. the code (verified / present / partial / interface-only / docs-only / missing) + fake-completion detection. |
| Blockers | `app/engines/blockers.py` | Classify what stands between a project and a credible release. |
| Recommendation | `app/engines/recommend.py` | Weighted "finish next" decision model; distinguishes finish-next from most-complete / most-ambitious / most-interesting. |
| Intent | `app/engines/intent.py` | Parse ChatGPT exports and extract decision candidates (proposed/approved/rejected/superseded/uncertain). |
| Dossier | `app/engines/dossier.py` | Assemble reconstructed intent, current reality, feature truth table, blockers, smallest credible release, and an ordered completion plan. |
| Prompt Forge | `app/engines/prompt_forge.py` | Turn a dossier/task into an execution-ready coding-agent prompt. |

## Adapters

- **GitHub** (`app/adapters/github.py`) — read-only by default; PAT + GitHub App
  (RS256 installation tokens). Portfolio scans use *shallow materialization*
  (tree + README + manifests + a bounded sample of source files) so the analysis
  engine runs on real content without full clones. Write methods (branch/commit/
  PR) exist only for approved Build Room deliveries.
- **AI providers** (`app/adapters/ai/`) — one interface, many providers
  (OpenAI-compatible, Anthropic, Gemini, OpenRouter, Ollama, custom) plus a
  zero-credential deterministic local embedding. The orchestrator resolves a
  provider per **role**, retrieves only the relevant context (chunks +
  decisions), and records every call in `model_runs`.
- **Sources** (`app/adapters/sources/`) — importer (ChatGPT/Markdown/JSON/CSV/
  HTML/ZIP) with chunking + local embeddings + intent extraction, and local-git /
  ZIP repository ingestion.

## Sandbox & queue

- The queue is the `sandbox_jobs` table. Write modes wait in `AWAITING_APPROVAL`
  until explicitly approved, then become `QUEUED`. The worker (`app/queue/
  worker.py`) claims jobs (`FOR UPDATE SKIP LOCKED` on Postgres) and dispatches.
- `app/sandbox/executor.py` runs commands inside a disposable Docker container
  with CPU/memory/PID/wall-time/output limits, network off by default, a minimal
  explicit env, and captures a reviewable unified diff. `analyze` mode is
  host-safe static analysis and never executes repository code.
- `app/services/git_service.py` delivers approved patches to a fresh `closeout/*`
  branch (never a protected/default branch, never force-push).

## Data model

36 SQLAlchemy entities (`app/models/`) covering users/credentials, sources/sync
runs, repositories and all GitHub-derived facts, families, claims/evidence,
blockers, readiness scores + components, recommendations, tasks, sandbox jobs/
logs/patches/test runs, release candidates, documents/chunks/intent/decisions,
AI providers/roles/runs, artifacts, and audit events. Secrets are Fernet-
encrypted; provenance, confidence, and soft-deletion are used where appropriate.

## Request lifecycle (a scan)

1. `POST /api/sources/{id}/scan` creates a `source_sync_run` and starts a worker
   thread.
2. `scan_service` walks the connection: lists repos, materializes each, persists
   commits/branches/PRs/issues/releases/workflows, and calls `analysis_service`
   (analysis → claims → scoring → blockers, all persisted with a snapshot).
3. `portfolio_service` recomputes families and recommendations and generates the
   single next action.
4. The web app streams staged progress from `GET /api/sources/sync/{id}/stream`
   (SSE) and lands the user on **Today**.
