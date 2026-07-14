"""Recommendation engine.

Picks the best project to *finish next* using a transparent weighted decision
model — distinct from 'most ambitious', 'most interesting', or 'most complete',
which are surfaced separately. Every ranking exposes its factor breakdown.
"""
from __future__ import annotations

from app.engines.blockers import largest_blocker
from app.engines.scoring import _recency

# Weights for the "finish next" decision. Emphasize closeness-to-release and
# existing implementation over ambition.
FINISH_WEIGHTS = {
    "release_readiness": 0.22,
    "functional_completeness": 0.20,
    "buildability": 0.14,
    "momentum": 0.12,
    "installation_quality": 0.10,
    "test_confidence": 0.08,
    "differentiation": 0.08,
    "maintenance_burden": 0.06,
}


def _finish_factors(cand: dict) -> dict:
    dims = cand.get("scores", {})
    meta = cand.get("meta", {})
    return {
        "release_readiness": dims.get("release_readiness", 0),
        "functional_completeness": dims.get("functional_completeness", 0),
        "buildability": dims.get("buildability", 0),
        "momentum": round(_recency(meta.get("last_commit_days")) * 100, 1),
        "installation_quality": dims.get("installation_quality", 0),
        "test_confidence": dims.get("test_confidence", 0),
        "differentiation": dims.get("differentiation", 0),
        "maintenance_burden": dims.get("maintenance_burden", 0),
    }


def _finish_score(cand: dict) -> float:
    f = _finish_factors(cand)
    total_w = sum(FINISH_WEIGHTS.values())
    base = sum(f[k] * w for k, w in FINISH_WEIGHTS.items()) / total_w
    # Penalty for release-blocking critical/high blockers.
    blockers = cand.get("blockers", [])
    penalty = 0.0
    for b in blockers:
        if not b.get("blocks_release"):
            continue
        penalty += {"critical": 10, "high": 6, "medium": 3, "low": 1}.get(b.get("severity"), 0)
    return round(max(0.0, base - min(penalty, 30)), 1)


def _estimate_work(finish_score: float, blocker_count: int) -> str:
    remaining = 100 - finish_score
    if remaining < 20 and blocker_count <= 1:
        return "~1–2 days"
    if remaining < 35:
        return "~3–5 days"
    if remaining < 55:
        return "~1–2 weeks"
    if remaining < 75:
        return "~3–4 weeks"
    return "several weeks"


def _smallest_release(cand: dict, biggest: dict | None) -> str:
    name = cand.get("name", "the project")
    analysis = cand.get("analysis", {})
    honesty = analysis.get("honesty_signals", {})
    parts = []
    if biggest:
        parts.append(f"resolve the {biggest['kind']} blocker ({biggest['title'].lower()})")
    unwired = len(honesty.get("empty_handlers", [])) + len(honesty.get("placeholder_pages", []))
    if unwired:
        parts.append(f"cut or finish the {unwired} unfinished UI surface(s)")
    if not analysis.get("has_install") and not (analysis.get("install") or {}).get("reproducible"):
        parts.append("add a one-command install path")
    core = "the core workflow"
    entry = analysis.get("entrypoints") or []
    if entry:
        core = f"the core workflow ({entry[0]})"
    action = ", ".join(parts) if parts else "polish the remaining rough edges"
    return f"Ship {core} of {name} for a single user: {action}. Defer every non-essential feature to a later version."


def _why(cand: dict, factors: dict) -> str:
    strengths = sorted(factors.items(), key=lambda kv: -kv[1])[:3]
    strong = ", ".join(f"{k.replace('_', ' ')} {v:.0f}" for k, v in strengths)
    ship = cand.get("scores", {}).get("__ship__", cand.get("ship_score", 0))
    return (
        f"Highest finish-next score: strongest on {strong}. "
        f"It already has real implementation and is closest to a credible release "
        f"(Ship Score {ship:.0f}/100), so finishing it returns value fastest."
    )


def rank_projects(candidates: list[dict]) -> dict:
    if not candidates:
        return {"recommended": None, "ranked": [], "categories": {}}

    enriched = []
    for c in candidates:
        factors = _finish_factors(c)
        score = _finish_score(c)
        biggest = largest_blocker(c.get("blockers", []))
        enriched.append({
            "cand": c,
            "factors": factors,
            "score": score,
            "biggest": biggest,
        })

    enriched.sort(key=lambda e: -e["score"])
    top_score = enriched[0]["score"]

    ranked = []
    for i, e in enumerate(enriched):
        c = e["cand"]
        biggest = e["biggest"]
        rec = {
            "rank": i + 1,
            "repository_id": c.get("repository_id"),
            "family_id": c.get("family_id"),
            "kind": "finish_next",
            "score": e["score"],
            "title": c.get("name", "Project"),
            "why": _why(c, e["factors"]),
            "smallest_release": _smallest_release(c, biggest),
            "largest_blocker": (biggest["title"] if biggest else "No release-blocking issues"),
            "estimated_work": _estimate_work(e["score"], len(c.get("blockers", []))),
            "factors": e["factors"],
            "why_not_higher": None,
        }
        if i > 0:
            gap = round(top_score - e["score"], 1)
            leader = enriched[0]["cand"].get("name", "the leader")
            weakest = min(e["factors"].items(), key=lambda kv: kv[1])
            rec["why_not_higher"] = (
                f"Ranks below {leader} by {gap} points — weakest on "
                f"{weakest[0].replace('_', ' ')} ({weakest[1]:.0f})."
            )
        ranked.append(rec)

    # Distinct categories
    def _ambition(c):
        a = c.get("analysis", {})
        return a.get("loc", 0) + len(a.get("platforms", [])) * 2000 + len(a.get("frameworks", [])) * 1000

    categories = {
        "finish_next": ranked[0]["repository_id"] if ranked else None,
        "most_complete": max(candidates, key=lambda c: c.get("scores", {}).get("__ship__", c.get("ship_score", 0))).get("repository_id"),
        "most_ambitious": max(candidates, key=_ambition).get("repository_id"),
        "most_interesting": max(candidates, key=lambda c: c.get("scores", {}).get("differentiation", 0)).get("repository_id"),
    }

    return {"recommended": ranked[0], "ranked": ranked, "categories": categories}
