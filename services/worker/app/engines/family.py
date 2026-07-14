"""Project Family detection.

Groups repositories that are really the same underlying product (rewrites,
platform variants, forks, copied libraries) using multiple independent signals —
never embeddings alone. Every inferred link carries the evidence behind it.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.util.text import cosine, embed, jaccard, name_tokens, normalize_name

# Signal weights for the combined similarity score.
SIGNAL_WEIGHTS = {
    "name": 0.30,
    "deps": 0.24,
    "structure": 0.14,
    "readme": 0.16,
    "files": 0.16,
}
LINK_THRESHOLD = 0.42


@dataclass
class FamilyMemberResult:
    repository_id: int
    role: str = "member"
    relationship_type: str | None = None
    similarity: float = 0.0
    signals: dict = field(default_factory=dict)
    evidence: list = field(default_factory=list)
    superseded_by_id: int | None = None


@dataclass
class FamilyResult:
    member_ids: list = field(default_factory=list)
    canonical_name: str = ""
    slug: str = ""
    purpose: str = ""
    canonical_repository_id: int | None = None
    members: list = field(default_factory=list)
    timeline: list = field(default_factory=list)
    reusable_components: list = field(default_factory=list)
    conflicting_decisions: list = field(default_factory=list)
    merge_strategy: str = ""
    confidence: str = "medium"


def _prep(repo: dict) -> dict:
    analysis = repo.get("analysis") or {}
    fp = analysis.get("fingerprints") or {}
    readme = analysis.get("readme") or {}
    readme_text = " ".join(
        [readme.get("description", "")] + (readme.get("claims") or [])
    ) or repo.get("description", "") or repo.get("name", "")
    return {
        "id": repo["id"],
        "name": repo.get("name", ""),
        "name_tokens": name_tokens(repo.get("name", "")),
        "norm_name": normalize_name(repo.get("name", "")),
        "deps": set(analysis.get("dependencies") or repo.get("dependencies") or []),
        "structure": set(fp.get("structure") or analysis.get("top_level") or []),
        "hashes": set(fp.get("hash_set") or []),
        "readme_vec": embed(readme_text),
        "primary_language": repo.get("primary_language") or analysis.get("primary_language"),
        "platforms": set(repo.get("platforms") or analysis.get("platforms") or []),
        "ship_score": repo.get("ship_score") or 0.0,
        "last_commit_at": repo.get("last_commit_at"),
        "description": readme.get("description") or repo.get("description") or "",
        "components": analysis.get("frameworks") or [],
    }


def _pair_signals(a: dict, b: dict) -> dict:
    name_sim = jaccard(a["name_tokens"], b["name_tokens"])
    if a["norm_name"] and a["norm_name"] == b["norm_name"]:
        name_sim = max(name_sim, 0.85)
    deps_sim = jaccard(a["deps"], b["deps"]) if (a["deps"] or b["deps"]) else 0.0
    struct_sim = jaccard(a["structure"], b["structure"]) if (a["structure"] or b["structure"]) else 0.0
    files_sim = jaccard(a["hashes"], b["hashes"]) if (a["hashes"] or b["hashes"]) else 0.0
    readme_sim = max(0.0, cosine(a["readme_vec"], b["readme_vec"]))
    return {
        "name": round(name_sim, 3),
        "deps": round(deps_sim, 3),
        "structure": round(struct_sim, 3),
        "readme": round(readme_sim, 3),
        "files": round(files_sim, 3),
    }


def _combined(signals: dict) -> float:
    return round(sum(signals[k] * w for k, w in SIGNAL_WEIGHTS.items()), 3)


def _is_link(signals: dict, combined: float) -> bool:
    # Strong single signals can link even if combined is moderate.
    if signals["files"] >= 0.5:  # copied files
        return True
    if signals["name"] >= 0.8 and signals["deps"] >= 0.25:
        return True
    # A shared distinctive name token plus corroboration links component splits
    # (backend/frontend) and platform variants that share little dependency-wise.
    if signals["name"] >= 0.5 and (signals["readme"] >= 0.33 or signals["structure"] >= 0.5 or signals["deps"] >= 0.3):
        return True
    return combined >= LINK_THRESHOLD


def _evidence_for(signals: dict) -> list[str]:
    ev = []
    if signals["name"] >= 0.5:
        ev.append(f"Similar names (name similarity {signals['name']:.2f})")
    if signals["deps"] >= 0.3:
        ev.append(f"Shared dependencies ({signals['deps']:.0%} overlap)")
    if signals["files"] >= 0.2:
        ev.append(f"Copied/identical source files ({signals['files']:.0%} hash overlap)")
    if signals["structure"] >= 0.4:
        ev.append(f"Similar project structure ({signals['structure']:.0%} overlap)")
    if signals["readme"] >= 0.4:
        ev.append(f"Similar documentation/description ({signals['readme']:.2f} cosine)")
    return ev or ["Weak combined similarity across signals"]


def _relationship(a: dict, b: dict, signals: dict) -> str:
    if signals["files"] >= 0.5:
        return "fork_or_copy"
    # Same underlying name (after normalizing versions) => it's a rewrite/successor.
    if a["norm_name"] and a["norm_name"] == b["norm_name"]:
        return "rewrite_or_successor"
    ap, bp = a["platforms"], b["platforms"]
    mob = {"mobile", "android", "ios"}
    if (ap & mob) != (bp & mob):
        return "platform_variant"
    if ("backend" in ap) != ("backend" in bp):
        return "component_split"
    return "related_experiment"


class _UnionFind:
    def __init__(self, ids):
        self.parent = {i: i for i in ids}

    def find(self, x):
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def detect_families(repos: list[dict]) -> list[FamilyResult]:
    """Return families (groups of >=2 related repos). Standalone repos are omitted."""
    prepped = {r["id"]: _prep(r) for r in repos}
    ids = list(prepped.keys())
    uf = _UnionFind(ids)
    pair_cache: dict[tuple[int, int], dict] = {}

    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            a, b = prepped[ids[i]], prepped[ids[j]]
            signals = _pair_signals(a, b)
            combined = _combined(signals)
            pair_cache[(ids[i], ids[j])] = {"signals": signals, "combined": combined}
            if _is_link(signals, combined):
                uf.union(ids[i], ids[j])

    groups: dict[int, list[int]] = {}
    for i in ids:
        groups.setdefault(uf.find(i), []).append(i)

    families: list[FamilyResult] = []
    for members in groups.values():
        if len(members) < 2:
            continue
        families.append(_build_family(members, prepped, pair_cache))
    families.sort(key=lambda f: -len(f.member_ids))
    return families


def _pair(pair_cache, a, b):
    key = (a, b) if (a, b) in pair_cache else (b, a)
    return pair_cache.get(key, {"signals": {k: 0 for k in SIGNAL_WEIGHTS}, "combined": 0})


def _build_family(members: list[int], prepped: dict, pair_cache: dict) -> FamilyResult:
    member_data = [prepped[m] for m in members]
    # canonical = strongest implementation (ship score, then LOC via structure size)
    canonical = max(member_data, key=lambda m: (m["ship_score"], len(m["hashes"])))
    canonical_id = canonical["id"]

    # canonical name: most common name token, else canonical repo name
    from collections import Counter
    tok_counter: Counter = Counter()
    for m in member_data:
        tok_counter.update(m["name_tokens"])
    common = [t for t, _ in tok_counter.most_common(3)]
    canonical_name = " ".join(w.capitalize() for w in common) if common else canonical["name"]
    slug = normalize_name(canonical_name).replace(" ", "-") or f"family-{canonical_id}"

    # purpose = best README description among members
    purpose = ""
    for m in sorted(member_data, key=lambda x: -len(x["description"])):
        if m["description"]:
            purpose = m["description"]
            break
    if not purpose:
        purpose = f"A group of {len(members)} related repositories forming the {canonical_name} product."

    results = []
    for m in member_data:
        best = _pair(pair_cache, m["id"], canonical_id) if m["id"] != canonical_id else {"signals": {}, "combined": 1.0}
        signals = best["signals"]
        superseded_by = None
        role = "canonical"
        rel = None
        if m["id"] != canonical_id:
            rel = _relationship(m, canonical, signals)
            role = "member"
            # superseded if clearly older / weaker rewrite of canonical
            if rel == "rewrite_or_successor" and m["ship_score"] < canonical["ship_score"]:
                superseded_by = canonical_id
        results.append(FamilyMemberResult(
            repository_id=m["id"],
            role=role,
            relationship_type=rel,
            similarity=best["combined"],
            signals=signals,
            evidence=_evidence_for(signals) if m["id"] != canonical_id else ["Canonical (strongest implementation)"],
            superseded_by_id=superseded_by,
        ))

    # timeline ordered by last commit
    timeline = []
    for m in sorted(member_data, key=lambda x: (x["last_commit_at"] or "")):
        timeline.append({
            "repository_id": m["id"],
            "name": m["name"],
            "last_commit_at": m["last_commit_at"],
            "ship_score": m["ship_score"],
        })

    # reusable components = frameworks/components shared by >1 member
    comp_counter: dict[str, int] = {}
    for m in member_data:
        for comp in m["components"]:
            comp_counter[comp] = comp_counter.get(comp, 0) + 1
    reusable = [c for c, n in comp_counter.items() if n > 1]

    superseded = [r for r in results if r.superseded_by_id]
    if superseded:
        names = ", ".join(prepped[r.repository_id]["name"] for r in superseded)
        merge_strategy = (
            f"Adopt {canonical['name']} as the canonical repository. "
            f"Salvage stronger modules from {names}, then archive the superseded rewrites."
        )
    else:
        merge_strategy = (
            f"Consolidate onto {canonical['name']} and extract the shared components "
            f"({', '.join(reusable) or 'common modules'}) into a single package."
        )

    # confidence from average combined similarity to canonical
    sims = [r.similarity for r in results if r.role != "canonical"]
    avg = sum(sims) / len(sims) if sims else 0.6
    confidence = "high" if avg >= 0.6 else "medium" if avg >= 0.4 else "low"

    return FamilyResult(
        member_ids=members,
        canonical_name=canonical_name,
        slug=slug,
        purpose=purpose,
        canonical_repository_id=canonical_id,
        members=results,
        timeline=timeline,
        reusable_components=reusable,
        merge_strategy=merge_strategy,
        confidence=confidence,
    )
