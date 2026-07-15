"""Blocker detection — what stands between a project and a credible release."""
from __future__ import annotations

from app.models.enums import BlockerKind, Severity

_SEV_RANK = {Severity.CRITICAL: 4, Severity.HIGH: 3, Severity.MEDIUM: 2, Severity.LOW: 1, Severity.INFO: 0}


def detect_blockers(analysis: dict, meta: dict, scores: dict, claims: dict) -> list[dict]:
    a = analysis or {}
    m = meta or {}
    out: list[dict] = []

    # --- Security (highest priority) ---
    sec = a.get("security") or []
    crit = [s for s in sec if s.get("severity") in ("critical", "high")]
    if crit:
        out.append({
            "kind": BlockerKind.SECURITY, "severity": Severity.CRITICAL if any(s["severity"] == "critical" for s in crit) else Severity.HIGH,
            "title": f"{len(crit)} exposed secret / credential finding(s)",
            "detail": "Potential secrets committed to the repository must be rotated and removed from history before any release.",
            "evidence": [f"{s['path']}:{s.get('line', '?')} — {s['title']}" for s in crit[:6]],
            "blocks_release": True,
        })

    # --- Build ---
    if not a.get("build_systems"):
        out.append({
            "kind": BlockerKind.BUILD, "severity": Severity.HIGH,
            "title": "No build/dependency system detected",
            "detail": "No package manifest or build tooling was found, so the project cannot be built reproducibly.",
            "evidence": [], "blocks_release": True,
        })
    elif m.get("build_status") == "failing":
        out.append({
            "kind": BlockerKind.BUILD, "severity": Severity.HIGH,
            "title": "Build is failing",
            "detail": "The most recent build/CI status is failing.",
            "evidence": a.get("ci_workflows", [])[:3], "blocks_release": True,
        })

    # --- Runtime ---
    if not a.get("entrypoints"):
        out.append({
            "kind": BlockerKind.RUNTIME, "severity": Severity.MEDIUM,
            "title": "No clear runnable entrypoint",
            "detail": "Could not locate a main entrypoint or start script; running the app may be unclear.",
            "evidence": [], "blocks_release": True,
        })

    # --- Product / honesty ---
    honesty = (claims or {}).get("honesty", {}).get("findings", [])
    unwired = [f for f in honesty if f["kind"] in ("unwired_actions", "placeholder_pages")]
    if unwired:
        total = sum(len(f.get("files", [])) or 1 for f in unwired)
        out.append({
            "kind": BlockerKind.PRODUCT, "severity": Severity.MEDIUM,
            "title": f"Unfinished interface surfaces ({total})",
            "detail": "Some UI actions/pages are placeholders or have empty handlers — they look done but do nothing.",
            "evidence": [f["title"] for f in unwired],
            "blocks_release": True,
        })
    if (claims or {}).get("claim_gap", 0) >= 0.5 and (a.get("readme") or {}).get("claims"):
        out.append({
            "kind": BlockerKind.DOCUMENTATION, "severity": Severity.MEDIUM,
            "title": "Documentation materially overstates implementation",
            "detail": f"Roughly {int(claims['claim_gap']*100)}% of documented claims are unverified or unsupported by code.",
            "evidence": [c["feature"] for c in claims.get("claims", []) if c["claim_status"] in ("unsupported", "contradicted")][:6],
            "blocks_release": True,
        })

    # --- Documentation ---
    readme = a.get("readme") or {}
    if not readme.get("present"):
        out.append({
            "kind": BlockerKind.DOCUMENTATION, "severity": Severity.MEDIUM,
            "title": "No README",
            "detail": "A new user cannot understand what this is or how to use it.",
            "evidence": [], "blocks_release": True,
        })

    # --- Distribution ---
    if not (a.get("install") or {}).get("reproducible"):
        out.append({
            "kind": BlockerKind.DISTRIBUTION, "severity": Severity.MEDIUM,
            "title": "No reproducible installation path",
            "detail": "No documented install commands or container build — installation from a clean machine is unproven.",
            "evidence": [], "blocks_release": True,
        })
    if not a.get("has_license"):
        out.append({
            "kind": BlockerKind.DISTRIBUTION, "severity": Severity.LOW if meta.get("visibility") == "private" else Severity.MEDIUM,
            "title": "No license",
            "detail": "Without a license, others cannot legally use or contribute to the project.",
            "evidence": [], "blocks_release": meta.get("visibility") != "private",
        })
    if not m.get("has_release_artifact"):
        out.append({
            "kind": BlockerKind.DISTRIBUTION, "severity": Severity.LOW,
            "title": "No release artifact",
            "detail": "There is no published release/build artifact yet.",
            "evidence": [], "blocks_release": True,
        })

    # --- Credential / external service ---
    if a.get("has_env_example"):
        out.append({
            "kind": BlockerKind.CREDENTIAL, "severity": Severity.INFO,
            "title": "Requires external configuration",
            "detail": "An example environment file indicates external services/keys are needed to run.",
            "evidence": [".env.example"], "blocks_release": False,
        })

    out.sort(key=lambda b: -_SEV_RANK.get(b["severity"], 0))
    return out


def largest_blocker(blockers: list[dict]) -> dict | None:
    release_blocking = [b for b in blockers if b.get("blocks_release")]
    pool = release_blocking or blockers
    if not pool:
        return None
    return max(pool, key=lambda b: _SEV_RANK.get(b["severity"], 0))
