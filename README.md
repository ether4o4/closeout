# CLOSEOUT — The Project Completion Engine

> Know what exists. Know what works. Ship the right thing.

CLOSEOUT is a self-hosted intelligence-and-execution system for developers and
builders who have accumulated many repositories, prototypes, notes, and
half-finished products. It inspects your real repositories and supporting source
material, reconstructs intent, compares claims against implementation, calculates
how close each project is to being releasable, and gives you a controlled
workspace to carry out the next completion task.

It answers four questions **with evidence**:

1. **What have I already built?**
2. **Which projects are actually the same underlying product?**
3. **Which project is closest to becoming valuable and releasable?**
4. **What exact sequence of actions will get it released?**

CLOSEOUT is opinionated. It will tell you when three repositories should become
one, when a slick front-end has no working backend, when a README claims features
that do not exist, when an older repo has a stronger implementation than its
rewrite, and when a project should simply be archived. Scores and judgments are
computed from **measurable signals** — never invented by a model — and every
model-generated sentence is labeled as inference, kept distinct from programmatic
evidence.

---

## Quick start

### Option A — Docker Compose (recommended)

```bash
cp .env.example .env
# edit .env and set a strong CLOSEOUT_SECRET_KEY (openssl rand -base64 48)
docker compose up --build
```

Open **http://localhost:3000**, create the local owner account, then either
**enable the demonstration workspace** (Sources → Enable demo) or connect a
read-only GitHub token and run your first scan.

### Option B — Local dev (SQLite, no Docker)

```bash
./scripts/dev.sh            # Linux / macOS
# or
pwsh ./scripts/start.ps1    # Windows PowerShell
```

- Web: http://localhost:3000
- API + OpenAPI docs: http://localhost:8000/docs

A Termux-friendly remote-client guide is in [`docs/TERMUX.md`](docs/TERMUX.md).

---

## The core workflow

CLOSEOUT is built around one complete vertical, not dozens of shallow screens:

```
Connect GitHub (read-only)
  → scan repositories (staged, live progress)
  → detect project families (multi-signal, with evidence)
  → generate an evidence-backed dossier
  → compute transparent Ship Scores
  → recommend ONE project + ONE next action
  → verify claims vs. reality
  → forge an execution-ready prompt / run a sandboxed job
  → review file changes
  → produce a release candidate (or a deliberate archive decision)
```

## Main sections

| Section | What it does |
| --- | --- |
| **Today** | One recommended project (Ship Next), one next action, changes since last scan, and only-serious portfolio risk. |
| **Portfolio** | Searchable inventory of every repository with stage, build/test/release status, Ship Score, disposition, and filters. |
| **Project Families** | Groups of repositories that are really the same product, with the evidence behind each relationship, a feature comparison matrix, and a merge strategy. |
| **Build Room** | Controlled, sandboxed execution: task modes, live logs, diffs, tests, security findings, and explicit approval for every write. |
| **Decision Ledger** | Permanent record of settled decisions; warns before you reopen them. |
| **Prompt Forge** | Turns a dossier/task into an execution-ready prompt for Claude Code, Codex, Copilot, a terminal agent, or a UI tool. |
| **Release Center** | Guides a project from "runs locally" to a real, checksummed release with a type-aware checklist. |
| **Sources** | Connect GitHub (App or token), local folders, ZIPs, ChatGPT exports, and documents. |
| **Settings** | AI providers + model roles, scoring weights, vault, encrypted backup/restore, security overview, audit log. |

## Architecture

```
apps/web        Next.js 14 App Router PWA (TypeScript/React) — same-origin proxy to the API
services/worker FastAPI (Python) — analysis engines, scoring, adapters, sandbox, queue, auth
                PostgreSQL (prod) / SQLite (local single-user) via SQLAlchemy + Alembic
```

The **engines are the substance** and are fully deterministic + unit-tested:
repository analysis, completion scoring (11 transparent dimensions), project-family
detection (name + dependencies + structure + README similarity + shared file
hashes), claim-vs-reality classification, blocker detection, and the weighted
recommendation model. AI providers are optional enrichment behind a clean adapter
interface. See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Security highlights

Local-first owner account · Argon2id passwords · signed session cookies · CSRF
protection · rate limiting · strict CSP + security headers · **read-only GitHub by
default** with explicit approval for every write · encrypted credential vault with
idle auto-lock · secret redaction · sandboxed code execution with CPU/memory/PID/
time/network limits · full audit log · encrypted backup/export · **no telemetry**.
See [`docs/SECURITY.md`](docs/SECURITY.md).

## Testing

```bash
# backend (engines, scoring, family detection, claims, auth, vault, API, migrations)
cd services/worker && pytest -q

# frontend
cd apps/web && npm run typecheck && npm run build

# end-to-end (Playwright)
cd apps/web && npx playwright test
```

CI (`.github/workflows/ci.yml`) builds the frontend, runs backend tests +
migration up/down, runs the Playwright end-to-end suite, and builds both Docker
images.

## Repository map

```
closeout/
├── apps/web/                  Next.js PWA (design system, typed API client, all screens)
│   ├── src/app/               routes: Today, Portfolio, Families, Build, Ledger, Forge, Releases, Sources, Settings
│   ├── src/components/        shell, onboarding, UI primitives, icons
│   ├── src/lib/               api client, shared types
│   ├── public/                PWA manifest, service worker, icons
│   └── e2e/                   Playwright end-to-end + responsive tests
├── services/worker/           FastAPI worker
│   ├── app/models/            36 SQLAlchemy entities
│   ├── app/engines/           analysis, scoring, family, claims, blockers, recommend, intent, dossier, prompt_forge
│   ├── app/adapters/          github, ai/ (providers + orchestrator), sources/ (importer, repos)
│   ├── app/services/          scan, analysis, portfolio, git delivery, backup
│   ├── app/sandbox/           isolated Docker executor
│   ├── app/queue/             PostgreSQL/SQLite-backed job worker
│   ├── app/api/               routers (auth, sources, portfolio, intent, build, config, demo)
│   ├── app/demo/              offline demonstration workspace generator
│   ├── migrations/            Alembic
│   └── tests/                 pytest suite
├── docs/                      architecture, security, VPS deploy, backup/restore, Termux
├── docker-compose.yml
├── scripts/                   dev.sh, start.ps1
└── .github/workflows/ci.yml
```

## License

MIT — see [`LICENSE`](LICENSE).
