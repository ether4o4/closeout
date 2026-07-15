"""Offline demonstration workspace.

Generates 12 real sample repository directories on disk (so the analysis engine
genuinely runs on them, rather than hardcoding results), plus example
conversations, decisions, and a release candidate. Everything is flagged
is_demo=True and never mixed with a connected user's live data.

Coverage required by the spec: 3 project families, 1 strong release candidate,
1 misleading README, 1 broken build, 1 mobile companion, 1 older repo with a
stronger feature implementation, 1 duplicate rewrite, and 1 archive candidate.
"""
from __future__ import annotations

import datetime as dt
import json
import textwrap
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.adapters.sources.importer import import_document
from app.config import get_settings
from app.db import utcnow
from app.models.enums import BuildStatus, SourceKind, TestStatus
from app.models.intent import Decision, ExtractedIntentItem, ImportedDocument
from app.models.repo import Repository
from app.models.source import SourceConnection
from app.services.analysis_service import analyze_repository
from app.services.portfolio_service import recompute_portfolio

settings = get_settings()


def _write(root: Path, rel: str, content: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(textwrap.dedent(content), encoding="utf-8")


def _ts_source(name: str, funcs: int, mock: bool = False) -> str:
    body = [f"// {name} module"]
    if mock:
        body.append("// mock data used as a placeholder until the API is wired")
        body.append("export const mockUsers = [{ id: 1, name: 'demo' }]; // TODO: replace with real API")
    for i in range(funcs):
        body.append(f"export function {name}_op{i}(a: number, b: number): number {{\n  return a + b + {i};\n}}")
    return "\n".join(body) + "\n"


def _py_source(name: str, funcs: int) -> str:
    body = [f'"""{name} module."""']
    for i in range(funcs):
        body.append(f"def {name}_op{i}(a, b):\n    return a + b + {i}")
    return "\n\n".join(body) + "\n"


SHARED_FORMAT = "export function formatDate(d){return new Date(d).toISOString().slice(0,10);}\nexport function slug(s){return s.toLowerCase().replace(/\\s+/g,'-');}\n"


def _pkg(name: str, deps: dict, scripts: dict | None = None) -> str:
    return json.dumps({
        "name": name, "version": "0.1.0",
        "scripts": scripts or {"dev": "vite", "build": "vite build", "test": "vitest run"},
        "dependencies": deps,
    }, indent=2)


def _build_repo_files(root: Path, spec: dict) -> None:
    root.mkdir(parents=True, exist_ok=True)
    for rel, content in spec.get("files", {}).items():
        _write(root, rel, content)


# ---- repository specifications -------------------------------------------------

def _specs() -> list[dict]:
    now = utcnow()

    def ago(days):
        return now - dt.timedelta(days=days)

    react_deps = {"react": "^18.2.0", "react-dom": "^18.2.0", "axios": "^1.6.0", "zod": "^3.22.0"}
    return [
        # ---- Family A: Aurora Notes (original, rewrite, mobile) ----
        {
            "name": "aurora-notes", "family": "aurora", "language": "TypeScript",
            "platforms_meta": "web", "last_commit": ago(140), "build_status": BuildStatus.PASSING,
            "test_status": TestStatus.PASSING, "meta": {"_release_count": 1, "_has_release_artifact": False, "_open_critical_issues": 0},
            "files": {
                "package.json": _pkg("aurora-notes", {**react_deps, "express": "^4.18.0", "pg": "^8.11.0", "bcrypt": "^5.1.0", "jsonwebtoken": "^9.0.0"}),
                "README.md": "# Aurora Notes\n\nA fast, private note-taking app with real accounts and sync.\n\n## Features\n- User authentication with sessions\n- Markdown notes\n- Full-text search\n- Postgres persistence\n\n## Install\n```\nnpm install\nnpm run dev\n```\n",
                "src/lib/format.ts": SHARED_FORMAT,
                "src/server/auth.ts": _ts_source("authentication", 12),
                "src/server/notes.ts": _ts_source("notes", 14),
                "src/server/search.ts": _ts_source("search", 8),
                "src/ui/Editor.tsx": _ts_source("editor", 10),
                "tests/auth.test.ts": "import {authentication_op0} from '../src/server/auth';\ntest('auth', ()=>{expect(authentication_op0(1,1)).toBe(2)})\n",
                "tests/notes.test.ts": "import {notes_op0} from '../src/server/notes';\ntest('notes', ()=>{expect(notes_op0(1,1)).toBe(2)})\n",
                "Dockerfile": "FROM node:20-slim\nWORKDIR /app\nCOPY . .\nRUN npm ci && npm run build\nCMD [\"npm\",\"start\"]\n",
                ".github/workflows/ci.yml": "name: ci\non: [push]\njobs:\n  build:\n    runs-on: ubuntu-latest\n    steps:\n      - run: npm ci && npm test\n",
                "LICENSE": "MIT License\n\nCopyright (c) 2024\n",
                ".env.example": "DATABASE_URL=\nJWT_SECRET=\n",
            },
        },
        {
            "name": "aurora-notes-v2", "family": "aurora", "language": "TypeScript",
            "platforms_meta": "web", "last_commit": ago(40), "build_status": BuildStatus.UNKNOWN,
            "test_status": TestStatus.NONE, "meta": {"_release_count": 0, "_has_release_artifact": False, "_open_critical_issues": 2},
            "files": {
                # Misleading README: claims far more than the code delivers.
                "package.json": _pkg("aurora-notes-v2", {**react_deps, "next": "^14.0.0"}),
                "README.md": "# Aurora Notes v2\n\nThe next generation of Aurora Notes.\n\n## Features\n- End-to-end encryption\n- Real-time collaboration\n- AI-powered summaries\n- Offline-first sync\n- Voice notes with transcription\n- Team workspaces\n\n## Install\n```\nnpm install\nnpm run dev\n```\n",
                "src/lib/format.ts": SHARED_FORMAT,  # copied from v1 (shared library)
                "src/app/page.tsx": _ts_source("home", 4, mock=True),
                "src/app/notes/page.tsx": "export default function Notes(){\n  // TODO: wire to backend\n  return <div>Notes coming soon</div>\n}\n",
                "src/components/Encryption.tsx": "export function Encryption(){\n  return <button onClick={() => {}}>Enable encryption</button> // placeholder, no handler\n}\n",
            },
        },
        {
            "name": "aurora-mobile", "family": "aurora", "language": "TypeScript",
            "platforms_meta": "mobile", "last_commit": ago(70), "build_status": BuildStatus.UNKNOWN,
            "test_status": TestStatus.NONE, "meta": {"_release_count": 0, "_has_release_artifact": False, "_open_critical_issues": 0},
            "files": {
                "package.json": _pkg("aurora-mobile", {"react-native": "0.73.0", "react": "^18.2.0", "axios": "^1.6.0", "zod": "^3.22.0", "react-native-webview": "^13.0.0"}),
                "README.md": "# Aurora Mobile\n\nNative mobile companion for Aurora Notes.\n\n## Features\n- Native offline notes\n- Camera capture\n- Push notifications\n\n## Install\n```\nnpm install\nnpx expo start\n```\n",
                "src/lib/format.ts": SHARED_FORMAT,
                "App.tsx": "import {WebView} from 'react-native-webview'\nexport default function App(){\n  return <WebView source={{uri:'https://aurora.app'}} />\n}\n",
                "src/screens/Notes.tsx": _ts_source("notesScreen", 5),
            },
        },
        # ---- Family B: Pulse Analytics (strong RC + backend split) ----
        {
            "name": "pulse-dashboard", "family": "pulse", "language": "TypeScript",
            "platforms_meta": "web", "last_commit": ago(9), "build_status": BuildStatus.PASSING,
            "test_status": TestStatus.PASSING, "meta": {"_release_count": 3, "_has_release_artifact": True, "_open_critical_issues": 0},
            "files": {
                "package.json": _pkg("pulse-dashboard", {**react_deps, "recharts": "^2.10.0", "@tanstack/react-query": "^5.0.0"}),
                "README.md": "# Pulse Dashboard\n\nAnalytics dashboard for product metrics. Ships as a Docker image.\n\n## Features\n- Metric charts\n- CSV export\n- Query builder\n- Auth via API\n\n## Install\n```\ndocker compose up --build\n```\n",
                "src/lib/pulse.ts": SHARED_FORMAT,
                "src/charts/MetricChart.tsx": _ts_source("metricChart", 12),
                "src/query/builder.ts": _ts_source("queryBuilder", 16),
                "src/export/csv.ts": _ts_source("csvExport", 8),
                "tests/query.test.ts": "import {queryBuilder_op0} from '../src/query/builder';\ntest('q', ()=>{expect(queryBuilder_op0(1,1)).toBe(2)})\n",
                "tests/csv.test.ts": "import {csvExport_op0} from '../src/export/csv';\ntest('csv', ()=>{expect(csvExport_op0(1,1)).toBe(2)})\n",
                "Dockerfile": "FROM node:20-slim\nWORKDIR /app\nCOPY . .\nRUN npm ci && npm run build\nEXPOSE 3000\nCMD [\"npm\",\"start\"]\n",
                "docker-compose.yml": "services:\n  web:\n    build: .\n    ports: [\"3000:3000\"]\n",
                ".github/workflows/ci.yml": "name: ci\non: [push]\njobs:\n  test:\n    runs-on: ubuntu-latest\n    steps: [{run: npm ci && npm test}]\n",
                "LICENSE": "Apache License 2.0\n",
                ".env.example": "API_URL=\n",
                "CHANGELOG.md": "# Changelog\n## 0.3.0\n- Query builder\n## 0.2.0\n- CSV export\n",
            },
        },
        {
            "name": "pulse-api", "family": "pulse", "language": "Python",
            "platforms_meta": "backend", "last_commit": ago(15), "build_status": BuildStatus.PASSING,
            "test_status": TestStatus.PASSING, "meta": {"_release_count": 1, "_has_release_artifact": False, "_open_critical_issues": 1},
            "files": {
                "pyproject.toml": "[project]\nname='pulse-api'\nversion='0.2.0'\ndependencies=['fastapi>=0.110','uvicorn>=0.29','sqlalchemy>=2.0','pydantic>=2.6']\n",
                "requirements.txt": "fastapi>=0.110\nuvicorn>=0.29\nsqlalchemy>=2.0\npydantic>=2.6\n",
                "README.md": "# Pulse API\n\nBackend service powering Pulse Dashboard metrics.\n\n## Features\n- Metrics ingestion\n- Query API\n- Auth tokens\n\n## Install\n```\npip install -r requirements.txt\nuvicorn app.main:app\n```\n",
                "app/main.py": "from fastapi import FastAPI\napp = FastAPI()\n@app.get('/health')\ndef health():\n    return {'ok': True}\n",
                "app/metrics.py": _py_source("metrics", 14),
                "app/query.py": _py_source("query", 12),
                "tests/test_metrics.py": "from app.metrics import metrics_op0\ndef test_m():\n    assert metrics_op0(1,1)==2\n",
                "Dockerfile": "FROM python:3.11-slim\nWORKDIR /app\nCOPY . .\nRUN pip install -r requirements.txt\nCMD [\"uvicorn\",\"app.main:app\",\"--host\",\"0.0.0.0\"]\n",
                ".github/workflows/ci.yml": "name: ci\non: [push]\njobs:\n  test:\n    runs-on: ubuntu-latest\n    steps: [{run: pip install -r requirements.txt && pytest}]\n",
                "LICENSE": "Apache License 2.0\n",
            },
        },
        # ---- Family C: Forge OS (ambitious prototype + shell experiment) ----
        {
            "name": "forge-os", "family": "forge", "language": "Rust",
            "platforms_meta": "cli/library", "last_commit": ago(60), "build_status": BuildStatus.PASSING,
            "test_status": TestStatus.PASSING, "meta": {"_release_count": 0, "_has_release_artifact": False, "_open_critical_issues": 3},
            "files": {
                "Cargo.toml": "[package]\nname='forge-os'\nversion='0.1.0'\n[dependencies]\ntokio='1'\n",
                "README.md": "# Forge OS\n\nAn experimental OS-style runtime and window manager.\n\n## Features\n- Process scheduler\n- Virtual filesystem\n- Window compositor\n\n## Install\n```\ncargo build --release\n```\n",
                "src/main.rs": "fn main(){ println!(\"forge-os\"); }\n" + "\n".join(f"fn task_{i}(a:i32)->i32{{a+{i}}}" for i in range(30)),
                "src/scheduler.rs": "\n".join(f"pub fn sched_{i}(a:i32)->i32{{a+{i}}}" for i in range(20)),
                "src/vfs.rs": "\n".join(f"pub fn vfs_{i}(a:i32)->i32{{a+{i}}}" for i in range(18)),
                "tests/basic.rs": "#[test]\nfn it_runs() { assert_eq!(1 + 1, 2); }\n",
                "LICENSE": "MIT License\n",
            },
        },
        {
            "name": "forge-shell", "family": "forge", "language": "Rust",
            "platforms_meta": "cli/library", "last_commit": ago(110), "build_status": BuildStatus.UNKNOWN,
            "test_status": TestStatus.NONE, "meta": {"_release_count": 0, "_has_release_artifact": False, "_open_critical_issues": 0},
            "files": {
                "Cargo.toml": "[package]\nname='forge-shell'\nversion='0.0.1'\n[dependencies]\ntokio='1'\n",
                "README.md": "# Forge Shell\n\nCompanion shell experiment for the Forge OS runtime.\n",
                "src/main.rs": "fn main(){ println!(\"forge-shell\"); }\n" + "\n".join(f"fn cmd_{i}(a:i32)->i32{{a+{i}}}" for i in range(12)),
            },
        },
        # ---- Standalones ----
        {
            "name": "quicktile", "family": None, "language": "Python",
            "platforms_meta": "cli/library", "last_commit": ago(25), "build_status": BuildStatus.PASSING,
            "test_status": TestStatus.PASSING, "meta": {"_release_count": 2, "_has_release_artifact": True, "_open_critical_issues": 0},
            "files": {
                "pyproject.toml": "[project]\nname='quicktile'\nversion='1.1.0'\ndependencies=['click>=8.1']\n",
                "README.md": "# Quicktile\n\nA tiny CLI to tile terminal windows. Released on PyPI.\n\n## Features\n- Tile layouts\n- Config file\n\n## Install\n```\npip install quicktile\n```\n",
                "quicktile/__init__.py": _py_source("tiler", 10),
                "quicktile/cli.py": _py_source("cli", 8),
                "tests/test_tiler.py": "from quicktile import tiler_op0\ndef test_t():\n    assert tiler_op0(1,1)==2\n",
                "LICENSE": "MIT License\n",
            },
        },
        {
            "name": "broken-builder", "family": None, "language": "JavaScript",
            "platforms_meta": "web", "last_commit": ago(30), "build_status": BuildStatus.FAILING,
            "test_status": TestStatus.FAILING, "meta": {"_release_count": 0, "_has_release_artifact": False, "_open_critical_issues": 4},
            "files": {
                "package.json": _pkg("broken-builder", {"react": "^18.2.0", "webpack": "^5.0.0"}),
                "README.md": "# Broken Builder\n\nA site builder. Build is currently failing.\n\n## Features\n- Drag and drop builder\n- Templates\n",
                "src/index.js": "import missing from './does-not-exist'\nexport function build(){ return missing() }\n",
                "src/builder.js": "export const AWS_KEY = 'AKIAIOSFODNN7EXAMPLE' // committed secret\n" + "export function b(){return 1}\n",
                ".github/workflows/ci.yml": "name: ci\non: [push]\njobs:\n  build:\n    runs-on: ubuntu-latest\n    steps: [{run: npm ci && npm run build}]\n",
            },
        },
        {
            "name": "old-scraper", "family": None, "language": "Python",
            "platforms_meta": "cli/library", "last_commit": ago(760), "build_status": BuildStatus.UNKNOWN,
            "test_status": TestStatus.NONE, "meta": {"_release_count": 0, "_has_release_artifact": False, "_open_critical_issues": 0},
            "disposition": "archive",
            "files": {
                "requirements.txt": "requests==2.20.0\nbeautifulsoup4==4.6.0\n",
                "README.md": "# Old Scraper\n\nA web scraper from 2022. Unmaintained.\n",
                "scraper.py": _py_source("scrape", 6),
            },
        },
        {
            "name": "devlog-cli", "family": None, "language": "Go",
            "platforms_meta": "cli/library", "last_commit": ago(45), "build_status": BuildStatus.PASSING,
            "test_status": TestStatus.PASSING, "meta": {"_release_count": 1, "_has_release_artifact": True, "_open_critical_issues": 0},
            "files": {
                "go.mod": "module github.com/demo/devlog-cli\n\ngo 1.22\n\nrequire github.com/spf13/cobra v1.8.0\n",
                "README.md": "# devlog-cli\n\nA CLI to keep a timestamped developer log from the terminal.\n\n## Features\n- Add and list entries\n- Tag entries\n- Export to Markdown\n\n## Install\n```\ngo install github.com/demo/devlog-cli@latest\n```\n",
                "main.go": "package main\n\nfunc main() { println(\"devlog\") }\n" + "\n".join(f"func log{i}(a int) int {{ return a + {i} }}" for i in range(14)),
                "cmd/root.go": "package cmd\n" + "\n".join(f"func Cmd{i}(a int) int {{ return a + {i} }}" for i in range(8)),
                "cmd/root_test.go": "package cmd\nimport \"testing\"\nfunc TestCmd0(t *testing.T){ if Cmd0(1)!=1 {t.Fail()} }\n",
                "LICENSE": "MIT License\n",
            },
        },
        {
            "name": "recipe-keeper", "family": None, "language": None,
            "platforms_meta": "web", "last_commit": ago(200), "build_status": BuildStatus.NO_BUILD,
            "test_status": TestStatus.NONE, "meta": {"_release_count": 0, "_has_release_artifact": False, "_open_critical_issues": 0},
            "files": {
                "README.md": "# Recipe Keeper\n\nAn idea for a recipe manager with meal planning and grocery lists.\n\n## Planned Features\n- Recipe import from URLs\n- Weekly meal planner\n- Auto grocery list\n- Nutrition tracking\n\n## Status\nConcept only — no implementation yet.\n",
                "NOTES.md": "Considering React + Supabase. Need to decide on the data model.\n",
            },
        },
    ]


def build_demo_workspace(db: Session, user_id: int) -> dict:
    """Create (or rebuild) the demo workspace for a user. Idempotent."""
    reset_demo_workspace(db, user_id)

    conn = SourceConnection(user_id=user_id, kind=SourceKind.DEMO, name="Demonstration workspace",
                            status="connected", read_only=True, is_demo=True, last_synced_at=utcnow())
    db.add(conn)
    db.flush()

    demo_root = settings.data_dir / "demo" / "repos"
    for spec in _specs():
        root = demo_root / spec["name"]
        _build_repo_files(root, spec)
        repo = Repository(
            user_id=user_id, connection_id=conn.id, is_demo=True, name=spec["name"],
            full_name=f"demo/{spec['name']}", owner="demo", visibility="private",
            clone_path=str(root), default_branch="main", primary_language=spec["language"],
            last_commit_at=spec["last_commit"], build_status=spec["build_status"],
            test_status=spec["test_status"], disposition=spec.get("disposition"),
            analysis={**spec["meta"]},
        )
        db.add(repo)
        db.flush()
        analyze_repository(db, repo)

    # example conversation import -> intent items
    convo = json.dumps([{
        "title": "Aurora Notes direction",
        "mapping": {
            "a": {"message": {"author": {"role": "user"}, "content": {"parts": [
                "Let's go with Postgres and JWT sessions for Aurora Notes auth."]}, "create_time": 1}},
            "b": {"message": {"author": {"role": "user"}, "content": {"parts": [
                "Actually, switch the v2 rewrite to Next.js app router."]}, "create_time": 2}},
            "c": {"message": {"author": {"role": "user"}, "content": {"parts": [
                "Don't use MongoDB for this, drop that idea."]}, "create_time": 3}},
            "d": {"message": {"author": {"role": "user"}, "content": {"parts": [
                "The original aurora-notes has the better auth implementation, keep that."]}, "create_time": 4}},
        },
    }])
    import_document(db, user_id=user_id, kind="chatgpt", title="Aurora Notes direction (demo)",
                    raw=convo, content_type="chatgpt", connection_id=conn.id, is_demo=True)

    # example confirmed decisions
    for stmt, tags in [
        ("Aurora Notes uses Postgres with JWT sessions for authentication.", ["tech_choice", "auth"]),
        ("The canonical Aurora repository is aurora-notes (v1); v2 is a superseded rewrite.", ["architecture"]),
        ("Pulse ships as a Docker image; Docker is the primary distribution target.", ["distribution"]),
    ]:
        db.add(Decision(user_id=user_id, is_demo=True, statement=stmt, status="approved",
                        decided_on=utcnow(), source="demo", tags=tags, confidence="high"))

    db.commit()
    portfolio = recompute_portfolio(db, user_id, is_demo=True)

    # a release candidate for the strong project
    from app.models.build import ReleaseCandidate
    pulse = db.scalar(select(Repository).where(Repository.user_id == user_id, Repository.is_demo.is_(True),
                                               Repository.name == "pulse-dashboard"))
    if pulse:
        db.add(ReleaseCandidate(
            user_id=user_id, is_demo=True, repository_id=pulse.id, version="0.3.0",
            targets=["docker", "web", "github_release"], status="draft",
            changelog="0.3.0 — query builder; 0.2.0 — CSV export",
            install_instructions="docker compose up --build", license="Apache-2.0",
            known_limitations="Auth relies on the external Pulse API being reachable.",
            checklist=[{"item": "Production build succeeds", "done": True},
                       {"item": "Image builds", "done": True},
                       {"item": "Image runs from clean state", "done": False},
                       {"item": "Changelog written", "done": True},
                       {"item": "Artifacts attached + checksummed", "done": False}],
        ))
    db.commit()
    return {"repositories": 12, **portfolio}


def reset_demo_workspace(db: Session, user_id: int) -> None:
    """Remove all demo data for a user (repos, families, decisions, docs, etc.)."""
    from app.models.analysis import (Blocker, FeatureClaim, FeatureEvidence, ProjectFamily,
                                      ProjectFamilyMember, ReadinessScore, Recommendation, ScoreComponent)
    from app.models.build import ReleaseCandidate, SandboxJob, Task
    from app.models.repo import Repository, RepositorySnapshot

    repo_ids = [r.id for r in db.scalars(select(Repository).where(
        Repository.user_id == user_id, Repository.is_demo.is_(True))).all()]
    if repo_ids:
        score_ids = [s.id for s in db.scalars(select(ReadinessScore).where(ReadinessScore.repository_id.in_(repo_ids))).all()]
        claim_ids = [c.id for c in db.scalars(select(FeatureClaim).where(FeatureClaim.repository_id.in_(repo_ids))).all()]
        if score_ids:
            db.execute(delete(ScoreComponent).where(ScoreComponent.readiness_score_id.in_(score_ids)))
        if claim_ids:
            db.execute(delete(FeatureEvidence).where(FeatureEvidence.claim_id.in_(claim_ids)))
        db.execute(delete(FeatureClaim).where(FeatureClaim.repository_id.in_(repo_ids)))
        db.execute(delete(ReadinessScore).where(ReadinessScore.repository_id.in_(repo_ids)))
        db.execute(delete(Blocker).where(Blocker.repository_id.in_(repo_ids)))
        db.execute(delete(RepositorySnapshot).where(RepositorySnapshot.repository_id.in_(repo_ids)))
    fam_ids = [f.id for f in db.scalars(select(ProjectFamily).where(ProjectFamily.user_id == user_id, ProjectFamily.is_demo.is_(True))).all()]
    if fam_ids:
        db.execute(delete(ProjectFamilyMember).where(ProjectFamilyMember.family_id.in_(fam_ids)))
    for model in (ProjectFamily, Recommendation, Task, ReleaseCandidate, ExtractedIntentItem, Decision):
        db.execute(delete(model).where(model.user_id == user_id, model.is_demo.is_(True)))
    db.execute(delete(SandboxJob).where(SandboxJob.user_id == user_id))
    for d in db.scalars(select(ImportedDocument).where(ImportedDocument.user_id == user_id, ImportedDocument.is_demo.is_(True))).all():
        from app.models.intent import DocumentChunk
        db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == d.id))
        db.delete(d)
    db.execute(delete(Repository).where(Repository.user_id == user_id, Repository.is_demo.is_(True)))
    db.execute(delete(SourceConnection).where(SourceConnection.user_id == user_id, SourceConnection.is_demo.is_(True)))
    db.commit()
