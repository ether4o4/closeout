"""Completion scoring engine.

Every score in CLOSEOUT is computed from measurable signals via documented
rules — never invented by a model. Each dimension is a weighted average of
normalized signals (each in [0,1]); the per-signal contributions are recorded so
the UI can render an exact "Why this score?" breakdown.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# Default weights for combining dimensions into the overall Ship Score.
DEFAULT_SHIP_WEIGHTS = {
    "buildability": 0.16,
    "functional_completeness": 0.16,
    "product_clarity": 0.08,
    "installation_quality": 0.10,
    "test_confidence": 0.09,
    "security_readiness": 0.10,
    "release_readiness": 0.12,
    "documentation_quality": 0.06,
    "differentiation": 0.05,
    "maintenance_burden": 0.08,  # scored as "low burden = high score"
}

DIMENSIONS = list(DEFAULT_SHIP_WEIGHTS.keys())


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def _recency(days: int | None) -> float:
    if days is None:
        return 0.3
    for limit, val in ((30, 1.0), (90, 0.8), (180, 0.6), (365, 0.4), (730, 0.2)):
        if days <= limit:
            return val
    return 0.1


@dataclass
class ScoreResult:
    dimensions: dict = field(default_factory=dict)
    ship_score: float = 0.0
    components: list = field(default_factory=list)
    weights: dict = field(default_factory=dict)


def build_context(analysis: dict, meta: dict) -> dict:
    """Flatten analysis + repo metadata into named signals in [0,1] or counts."""
    a = analysis or {}
    m = meta or {}
    readme = a.get("readme") or {}
    honesty = a.get("honesty_signals") or {}
    sec = a.get("security") or []
    sev_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for s in sec:
        sev_counts[s.get("severity", "low")] = sev_counts.get(s.get("severity", "low"), 0) + 1

    build_status = m.get("build_status", "unknown")
    test_status = m.get("test_status", "unknown")
    return {
        "has_build_system": bool(a.get("build_systems")),
        "build_passing": build_status == "passing",
        "build_failing": build_status == "failing",
        "no_build": build_status == "no_build",
        "has_dockerfile": bool(a.get("has_dockerfile")),
        "has_ci": bool(a.get("has_ci")),
        "has_tests": bool(a.get("has_tests")),
        "test_frameworks": len(a.get("test_frameworks") or []),
        "test_files": a.get("test_file_count", 0),
        "test_passing": test_status == "passing",
        "test_failing": test_status == "failing",
        "has_readme": bool(readme.get("present")),
        "readme_len": readme.get("length", 0),
        "has_install_docs": bool((a.get("install") or {}).get("has_install_docs")),
        "reproducible_install": bool((a.get("install") or {}).get("reproducible")),
        "has_license": bool(a.get("has_license")),
        "has_env_example": bool(a.get("has_env_example")),
        "entrypoint": bool(a.get("entrypoints")),
        "primary_workflow": bool(a.get("primary_workflow_present")),
        "loc": a.get("loc", 0),
        "file_count": a.get("file_count", 0),
        "framework_count": len(a.get("frameworks") or []),
        "platform_count": len(a.get("platforms") or []),
        "dep_count": len(a.get("dependencies") or []),
        "last_commit_days": m.get("last_commit_days"),
        "open_critical_issues": m.get("open_critical_issues", 0),
        "has_release_artifact": bool(m.get("has_release_artifact")),
        "release_count": m.get("release_count", 0),
        "claim_gap": float(m.get("claim_gap", 0.0)),  # 0 good, 1 bad
        "mock_hits": len(honesty.get("mock_hits") or []),
        "todo_count": honesty.get("todo_count", 0),
        "empty_handlers": len(honesty.get("empty_handlers") or []),
        "placeholder_pages": len(honesty.get("placeholder_pages") or []),
        "sec_critical": sev_counts["critical"],
        "sec_high": sev_counts["high"],
        "sec_medium": sev_counts["medium"],
        "is_mobile": "mobile" in (a.get("platforms") or []) or "android" in (a.get("platforms") or []),
    }


def _signal_specs(c: dict) -> dict[str, list[tuple]]:
    """Return {dimension: [(signal, label, value, weight, detail), ...]}.

    value is a normalized [0,1] measurement; weight is the relative importance.
    """
    loc = c["loc"]
    return {
        "buildability": [
            ("has_build_system", "Declares a build/dependency system", 1.0 if c["has_build_system"] else 0.0, 2.0,
             "Found manifests / build tooling" if c["has_build_system"] else "No package/build manifest detected"),
            ("build_status", "CI/build reported passing", 1.0 if c["build_passing"] else (0.0 if c["build_failing"] else 0.4), 2.5,
             f"build_status={'passing' if c['build_passing'] else 'failing' if c['build_failing'] else 'unknown'}"),
            ("has_dockerfile", "Reproducible container build", 1.0 if c["has_dockerfile"] else 0.0, 1.0,
             "Dockerfile present" if c["has_dockerfile"] else "No Dockerfile"),
            ("has_ci", "CI workflow present", 1.0 if c["has_ci"] else 0.0, 1.0,
             "CI configured" if c["has_ci"] else "No CI workflow"),
        ],
        "functional_completeness": [
            ("entrypoint", "Has a runnable entrypoint", 1.0 if c["entrypoint"] else 0.0, 1.5, ""),
            ("primary_workflow", "Primary workflow appears implemented", 1.0 if c["primary_workflow"] else 0.0, 2.5, ""),
            ("substance", "Substantial implementation (LOC)", _clamp(loc / 4000.0), 2.0, f"{loc} LOC"),
            ("claim_gap", "Claims backed by code (inverse gap)", 1.0 - c["claim_gap"], 2.0, f"claim gap={c['claim_gap']:.2f}"),
            ("mock_free", "Few mock/placeholder markers in source", _clamp(1.0 - (c["mock_hits"] + c["placeholder_pages"]) / 8.0), 1.5,
             f"{c['mock_hits']} mock, {c['placeholder_pages']} placeholder"),
            ("wired_actions", "Interface actions are wired", _clamp(1.0 - c["empty_handlers"] / 6.0), 1.0,
             f"{c['empty_handlers']} empty handlers"),
        ],
        "product_clarity": [
            ("has_readme", "README present", 1.0 if c["has_readme"] else 0.0, 1.5, ""),
            ("readme_depth", "README explains the product", _clamp(c["readme_len"] / 1500.0), 1.5, f"{c['readme_len']} chars"),
            ("focused_platforms", "Focused platform set", 1.0 if c["platform_count"] in (1, 2) else 0.5, 1.0,
             f"{c['platform_count']} platforms"),
        ],
        "installation_quality": [
            ("install_docs", "Install instructions documented", 1.0 if c["has_install_docs"] else 0.0, 2.0, ""),
            ("reproducible", "Reproducible install path", 1.0 if c["reproducible_install"] else 0.0, 2.0, ""),
            ("env_example", "Example environment file", 1.0 if c["has_env_example"] else 0.0, 1.0, ""),
            ("docker", "Container image available", 1.0 if c["has_dockerfile"] else 0.0, 1.0, ""),
        ],
        "test_confidence": [
            ("has_tests", "Tests exist", 1.0 if c["has_tests"] else 0.0, 1.5, ""),
            ("test_volume", "Meaningful number of test files", _clamp(c["test_files"] / 12.0), 1.5, f"{c['test_files']} test files"),
            ("test_status", "Tests reported passing", 1.0 if c["test_passing"] else (0.0 if c["test_failing"] else 0.4), 2.0, ""),
            ("framework", "Uses a test framework", 1.0 if c["test_frameworks"] else 0.0, 1.0, ""),
        ],
        "security_readiness": [
            ("no_critical", "No critical secrets/leaks", 1.0 if c["sec_critical"] == 0 else 0.0, 3.0,
             f"{c['sec_critical']} critical findings"),
            ("no_high", "No high-severity findings", _clamp(1.0 - c["sec_high"] / 3.0), 2.0, f"{c['sec_high']} high findings"),
            ("has_license", "License present", 1.0 if c["has_license"] else 0.0, 1.0, ""),
            ("env_hygiene", "Secrets kept out of repo", 1.0 if c["sec_high"] == 0 and c["sec_critical"] == 0 else 0.3, 1.5, ""),
        ],
        "release_readiness": [
            ("artifact", "Has a real release artifact", 1.0 if c["has_release_artifact"] else 0.0, 2.5, ""),
            ("build_ok", "Builds successfully", 1.0 if c["build_passing"] else 0.3, 1.5, ""),
            ("no_critical_issues", "No open critical issues", _clamp(1.0 - c["open_critical_issues"] / 5.0), 1.0,
             f"{c['open_critical_issues']} critical issues"),
            ("install_ok", "Installable by a new user", 1.0 if c["reproducible_install"] else 0.0, 1.5, ""),
            ("licensed", "License present", 1.0 if c["has_license"] else 0.0, 0.5, ""),
        ],
        "documentation_quality": [
            ("readme", "README present", 1.0 if c["has_readme"] else 0.0, 1.5, ""),
            ("depth", "Documentation depth", _clamp(c["readme_len"] / 2500.0), 1.5, ""),
            ("install", "Install/usage documented", 1.0 if c["has_install_docs"] else 0.0, 1.0, ""),
            ("honest", "Docs match implementation", 1.0 - c["claim_gap"], 1.5, ""),
        ],
        "differentiation": [
            # Heuristic — clearly labeled as such in the UI.
            ("custom_logic", "Meaningful custom implementation", _clamp(loc / 5000.0), 1.5, "heuristic (LOC)"),
            ("stack_combo", "Non-trivial stack combination", _clamp(c["framework_count"] / 4.0), 1.0, "heuristic"),
            ("described", "Clear value proposition", _clamp(c["readme_len"] / 2000.0), 1.0, "heuristic"),
        ],
        "maintenance_burden": [
            # Higher score = LOWER burden (better to ship/maintain).
            ("recency", "Recently maintained", _recency(c["last_commit_days"]), 1.5, f"{c['last_commit_days']} days since commit" if c["last_commit_days"] is not None else "unknown"),
            ("size_sanity", "Manageable size", _clamp(1.0 - max(0, loc - 30000) / 100000.0), 1.0, f"{loc} LOC"),
            ("dep_sanity", "Reasonable dependency count", _clamp(1.0 - max(0, c["dep_count"] - 40) / 120.0), 1.0, f"{c['dep_count']} deps"),
            ("low_debt", "Low visible tech debt (TODO/FIXME)", _clamp(1.0 - c["todo_count"] / 40.0), 1.0, f"{c['todo_count']} TODO/FIXME"),
        ],
    }


def compute_scores(analysis: dict, meta: dict, weights: dict | None = None) -> ScoreResult:
    c = build_context(analysis, meta)
    specs = _signal_specs(c)
    ship_weights = {**DEFAULT_SHIP_WEIGHTS, **(weights or {})}

    result = ScoreResult(weights=ship_weights)
    for dim, signals in specs.items():
        total_w = sum(w for *_, w, _ in signals) or 1.0
        dim_score = 0.0
        for signal, label, value, weight, detail in signals:
            value = _clamp(value)
            contribution = value * weight / total_w * 100.0
            dim_score += contribution
            result.components.append({
                "dimension": dim,
                "signal": signal,
                "label": label,
                "value": round(value, 4),
                "weight": weight,
                "contribution": round(contribution, 2),
                "detail": detail,
            })
        result.dimensions[dim] = round(dim_score, 1)

    total_ship_w = sum(ship_weights.values()) or 1.0
    ship = sum(result.dimensions[d] * ship_weights.get(d, 0) for d in DIMENSIONS) / total_ship_w
    result.ship_score = round(ship, 1)
    return result
