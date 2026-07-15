"""Project dossier assembly.

Combines analysis, scoring, claims, and blockers into the structured dossier:
reconstructed intent, current reality, feature truth table, blockers, smallest
credible release, and an ordered completion plan. Deterministic; any model-added
narrative is stored separately and labeled as inference.
"""
from __future__ import annotations

from app.engines.blockers import largest_blocker
from app.models.enums import BlockerKind, FeatureTruth


def _reality(analysis: dict, meta: dict, claims: dict) -> list[dict]:
    a = analysis or {}
    honesty = a.get("honesty_signals") or {}
    install = a.get("install") or {}
    readme = a.get("readme") or {}
    checks = [
        ("Can it install?", bool(install.get("reproducible")), "Reproducible install path" if install.get("reproducible") else "No documented/reproducible install"),
        ("Can it build?", bool(a.get("build_systems")) and meta.get("build_status") != "failing", "Build system present" if a.get("build_systems") else "No build system"),
        ("Can it run?", bool(a.get("entrypoints")), f"Entrypoint(s): {', '.join(a.get('entrypoints', [])[:3])}" if a.get("entrypoints") else "No runnable entrypoint found"),
        ("Can a new user understand it?", bool(readme.get("present")) and readme.get("length", 0) > 300, f"README {readme.get('length', 0)} chars"),
        ("Does the principal workflow function?", bool(a.get("primary_workflow_present")), "Primary workflow implemented" if a.get("primary_workflow_present") else "Primary workflow unclear/incomplete"),
        ("Does it use real data?", len(honesty.get("mock_hits", [])) < 3, f"{len(honesty.get('mock_hits', []))} mock/placeholder file(s)"),
        ("Are important controls connected?", len(honesty.get("empty_handlers", [])) == 0, f"{len(honesty.get('empty_handlers', []))} empty handler(s)"),
        ("Are tests meaningful?", bool(a.get("has_tests")) and a.get("test_file_count", 0) >= 3, f"{a.get('test_file_count', 0)} test file(s)"),
        ("Is there a release artifact?", bool(meta.get("has_release_artifact")), "Release artifact present" if meta.get("has_release_artifact") else "No release artifact"),
        ("Is deployment reproducible?", bool(a.get("has_dockerfile")) or bool(a.get("has_ci")), "Docker/CI present" if (a.get("has_dockerfile") or a.get("has_ci")) else "No container/CI"),
    ]
    return [{"question": q, "ok": ok, "note": note} for q, ok, note in checks]


def _reconstructed_intent(analysis: dict, claims: dict) -> dict:
    claim_list = claims.get("claims", [])
    by_truth = {}
    for c in claim_list:
        by_truth.setdefault(c["truth"], []).append(c["feature"])
    readme = analysis.get("readme") or {}
    return {
        "explicit_claims": readme.get("claims", []),
        "description": readme.get("description", ""),
        "verified_in_code": by_truth.get(FeatureTruth.VERIFIED_WORKING, []) + by_truth.get(FeatureTruth.PRESENT_UNVERIFIED, []),
        "partially_implemented": by_truth.get(FeatureTruth.PARTIAL, []) + by_truth.get(FeatureTruth.INTERFACE_ONLY, []),
        "planned_or_docs_only": by_truth.get(FeatureTruth.DOCS_ONLY, []) + by_truth.get(FeatureTruth.MISSING, []),
        "ai_inference": [],  # populated only when an intent-reconstructor model is configured
        "ai_inference_note": "No inference model configured — intent is reconstructed from programmatic evidence only.",
    }


def _completion_plan(analysis: dict, blockers: list[dict], claims: dict) -> list[dict]:
    """Ordered plan derived from blockers + honesty findings, with deps/verify/rollback."""
    order_by_kind = {
        BlockerKind.SECURITY: 0, BlockerKind.BUILD: 1, BlockerKind.RUNTIME: 2,
        BlockerKind.PRODUCT: 3, BlockerKind.ARCHITECTURE: 4, BlockerKind.DOCUMENTATION: 5,
        BlockerKind.DISTRIBUTION: 6, BlockerKind.CREDENTIAL: 7,
    }
    ordered = sorted(blockers, key=lambda b: order_by_kind.get(b["kind"], 9))
    steps = []
    prev_id = None
    for i, b in enumerate(ordered):
        if not b.get("blocks_release") and b["kind"] != BlockerKind.CREDENTIAL:
            continue
        step_id = i + 1
        verify, rollback, criteria = _step_guidance(b)
        steps.append({
            "order": step_id,
            "title": _step_title(b),
            "detail": b["detail"],
            "category": b["kind"],
            "severity": b["severity"],
            "depends_on": [prev_id] if prev_id else [],
            "verification": verify,
            "rollback": rollback,
            "completion_criteria": criteria,
            "estimated_effort": _effort(b),
            "files": b.get("evidence", [])[:5],
        })
        prev_id = step_id
    if not steps:
        steps.append({
            "order": 1, "title": "Cut scope and cut a first release",
            "detail": "No release-blocking issues detected. Define v0.1 scope, freeze it, and produce a release artifact.",
            "category": "distribution", "severity": "info", "depends_on": [],
            "verification": "Build succeeds and produces a versioned artifact with checksum.",
            "rollback": "Delete the draft release; no code changes required.",
            "completion_criteria": "A downloadable/deployable v0.1 artifact exists.",
            "estimated_effort": "~1 day", "files": [],
        })
    return steps


def _step_title(b: dict) -> str:
    return {
        BlockerKind.SECURITY: "Remove exposed secrets and rotate credentials",
        BlockerKind.BUILD: "Fix the build so it runs reproducibly",
        BlockerKind.RUNTIME: "Establish a clear runnable entrypoint",
        BlockerKind.PRODUCT: "Finish or cut unfinished interface surfaces",
        BlockerKind.DOCUMENTATION: "Align documentation with actual implementation",
        BlockerKind.DISTRIBUTION: "Add a reproducible install/release path",
        BlockerKind.CREDENTIAL: "Document required external configuration",
        BlockerKind.ARCHITECTURE: "Resolve the architecture conflict",
    }.get(b["kind"], b["title"])


def _step_guidance(b: dict):
    k = b["kind"]
    if k == BlockerKind.SECURITY:
        return (
            "Scan confirms no secrets remain; git history is clean; keys rotated.",
            "Restore prior config from a secure secret store; revert commit if needed.",
            "Zero critical/high secret findings; secrets loaded from environment only.",
        )
    if k == BlockerKind.BUILD:
        return (
            "`docker compose build` (or the documented build) succeeds from a clean checkout.",
            "Revert the build-config commit; the previous state is unchanged.",
            "A clean machine can build the project with one documented command.",
        )
    if k == BlockerKind.PRODUCT:
        return (
            "Every shipped control performs a real action; no empty handlers/placeholder pages remain in the release scope.",
            "Feature-flag or remove the incomplete surface; revert the commit.",
            "All interface actions in the release scope are wired or explicitly removed.",
        )
    if k == BlockerKind.DISTRIBUTION:
        return (
            "A new user installs and runs from documented instructions on a clean machine.",
            "Remove the added packaging config; no runtime code affected.",
            "Install works end-to-end from the README on a clean environment.",
        )
    return (
        "Re-run analysis; the blocker no longer appears.",
        "Revert the change; the previous state is restored.",
        "The blocker condition is measurably resolved.",
    )


def _effort(b: dict) -> str:
    return {"critical": "~1–2 days", "high": "~1–2 days", "medium": "~half a day", "low": "~1–2 hours", "info": "~1 hour"}.get(b["severity"], "~half a day")


def _smallest_credible_release(analysis: dict, name: str, biggest: dict | None) -> str:
    entry = (analysis.get("entrypoints") or ["the core workflow"])[0]
    base = f"A single-user v0.1 of {name} that runs {entry} end-to-end with real data"
    if biggest:
        return f"{base}, after resolving the {biggest['kind']} blocker. Cut every feature not required for that one workflow."
    return f"{base}. Freeze scope and ship; defer all extras."


def build_dossier(*, name: str, analysis: dict, meta: dict, scores: dict,
                  claims: dict, blockers: list[dict]) -> dict:
    biggest = largest_blocker(blockers)
    return {
        "name": name,
        "reconstructed_intent": _reconstructed_intent(analysis, claims),
        "current_reality": _reality(analysis, meta, claims),
        "feature_truth_table": claims.get("claims", []),
        "claim_vs_reality": _claim_vs_reality(claims),
        "blockers": blockers,
        "largest_blocker": biggest,
        "smallest_credible_release": _smallest_credible_release(analysis, name, biggest),
        "completion_plan": _completion_plan(analysis, blockers, claims),
        "honesty": claims.get("honesty", {}),
        "scores": scores,
    }


def _claim_vs_reality(claims: dict) -> list[dict]:
    """Condensed claim -> status report for the honest-verification view."""
    return [
        {
            "claim": c["feature"],
            "status": c["claim_status"],
            "rationale": c["rationale"],
            "evidence": c["evidence"],
        }
        for c in claims.get("claims", [])
    ]
