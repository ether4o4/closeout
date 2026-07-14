"""Claim-vs-reality classification and fake-completion detection.

Compares documented capability claims against the actual codebase evidence and
labels each one. Also surfaces "honest verification" findings: mock data in
production paths, unwired buttons, placeholder pages, commented-out core logic.
"""
from __future__ import annotations

from app.models.enums import ClaimStatus, EvidenceKind, FeatureTruth
from app.util.text import content_tokens

# FeatureTruth -> claim-vs-reality status + gap penalty (0 good .. 1 bad).
TRUTH_TO_STATUS = {
    FeatureTruth.VERIFIED_WORKING: (ClaimStatus.VERIFIED, 0.0),
    FeatureTruth.PRESENT_UNVERIFIED: (ClaimStatus.PLAUSIBLE_UNVERIFIED, 0.2),
    FeatureTruth.PARTIAL: (ClaimStatus.PARTIAL, 0.5),
    FeatureTruth.INTERFACE_ONLY: (ClaimStatus.PARTIAL, 0.6),
    FeatureTruth.DOCS_ONLY: (ClaimStatus.UNSUPPORTED, 1.0),
    FeatureTruth.MISSING: (ClaimStatus.UNSUPPORTED, 1.0),
    FeatureTruth.SUPERSEDED: (ClaimStatus.CONTRADICTED, 0.8),
}

UI_DIR_HINTS = ("component", "components", "ui", "pages", "app/", "views", "screens", "src/app")
LOGIC_DIR_HINTS = ("api", "service", "services", "server", "backend", "lib", "core", "engine", "model", "models", "handler", "controller", "worker")
GENERIC = {"support", "supports", "feature", "features", "system", "management", "manager", "tool", "simple", "easy", "fast", "modern", "full", "complete", "powerful", "built", "based", "custom", "data", "user", "users"}


def classify_claims(analysis: dict) -> dict:
    a = analysis or {}
    readme = a.get("readme") or {}
    claims_text = readme.get("claims") or []
    paths = [p.lower() for p in (a.get("fingerprints") or {}).get("file_hashes", {}).keys()]
    paths += [p.lower() for p in (a.get("top_level") or [])]
    deps = [d.lower() for d in (a.get("dependencies") or [])]
    frameworks = [f.lower() for f in (a.get("frameworks") or [])]
    honesty = a.get("honesty_signals") or {}
    mock_files = set(honesty.get("mock_hits") or [])
    platforms = a.get("platforms") or []

    results = []
    gap_values = []
    for claim in claims_text:
        toks = [t for t in content_tokens(claim) if t not in GENERIC]
        if not toks:
            continue
        matched_files = [p for p in paths if any(t in p for t in toks)]
        matched_deps = [d for d in deps if any(t in d for t in toks)]
        matched_fw = [f for f in frameworks if any(t in f for t in toks)]
        has_code = bool(matched_files or matched_deps or matched_fw)

        test_hits = [p for p in matched_files if "test" in p or "spec" in p]
        logic_hits = [p for p in matched_files if any(h in p for h in LOGIC_DIR_HINTS)]
        ui_hits = [p for p in matched_files if any(h in p for h in UI_DIR_HINTS)]
        mock_near = any(p in {m.lower() for m in mock_files} for p in matched_files)

        # webview-only mobile claim contradiction
        native_claim = any(w in claim.lower() for w in ("native", "offline", "camera", "sensor", "bluetooth", "background"))
        webview_only = ("react-native-webview" in deps or "webview" in " ".join(deps)) and not logic_hits

        if not has_code:
            truth = FeatureTruth.DOCS_ONLY
            rationale = "Mentioned in documentation but no matching code, dependency, or module found."
        elif native_claim and webview_only and ("mobile" in platforms or "android" in platforms):
            truth = FeatureTruth.PARTIAL
            rationale = "Mobile app appears to wrap a web view; native capability claim is not backed by native modules."
        elif mock_near:
            truth = FeatureTruth.PARTIAL
            rationale = "Related files contain mock/placeholder markers — partially implemented."
        elif test_hits:
            truth = FeatureTruth.VERIFIED_WORKING
            rationale = "Backed by implementation and exercised by tests."
        elif ui_hits and not logic_hits:
            truth = FeatureTruth.INTERFACE_ONLY
            rationale = "Interface files reference this, but no backing logic/service was found."
        else:
            truth = FeatureTruth.PRESENT_UNVERIFIED
            rationale = "Implementation code present; not verified by tests or runtime."

        status, gap = TRUTH_TO_STATUS[truth]
        gap_values.append(gap)

        evidence = []
        for p in matched_files[:4]:
            evidence.append({"kind": EvidenceKind.PROGRAMMATIC, "label": f"File: {p}", "path": p, "supports": truth != FeatureTruth.DOCS_ONLY})
        for d in matched_deps[:2]:
            evidence.append({"kind": EvidenceKind.PROGRAMMATIC, "label": f"Dependency: {d}", "path": None, "supports": True})
        for t in test_hits[:2]:
            evidence.append({"kind": EvidenceKind.PROGRAMMATIC, "label": f"Test: {t}", "path": t, "supports": True})
        if not evidence:
            evidence.append({"kind": EvidenceKind.DOCUMENTATION, "label": "README claim only", "path": None, "supports": False})

        confidence = "high" if len(matched_files) >= 2 or test_hits else "medium" if has_code else "low"
        results.append({
            "feature": claim,
            "source": "readme",
            "claim_text": claim,
            "truth": truth,
            "claim_status": status,
            "confidence": confidence,
            "rationale": rationale,
            "evidence": evidence,
        })

    if gap_values:
        claim_gap = round(sum(gap_values) / len(gap_values), 3)
    else:
        claim_gap = 0.1  # nothing claimed => little overstatement risk

    return {
        "claims": results,
        "claim_gap": claim_gap,
        "honesty": summarize_honesty(analysis),
    }


def summarize_honesty(analysis: dict) -> dict:
    a = analysis or {}
    h = a.get("honesty_signals") or {}
    findings = []
    if h.get("empty_handlers"):
        findings.append({"kind": "unwired_actions", "severity": "medium",
                         "title": f"{len(h['empty_handlers'])} interface action(s) with empty handlers",
                         "files": h["empty_handlers"][:8]})
    if h.get("placeholder_pages"):
        findings.append({"kind": "placeholder_pages", "severity": "medium",
                         "title": f"{len(h['placeholder_pages'])} placeholder page(s)",
                         "files": h["placeholder_pages"][:8]})
    if h.get("mock_hits"):
        findings.append({"kind": "mock_data", "severity": "low",
                         "title": f"{len(h['mock_hits'])} file(s) with mock/placeholder markers",
                         "files": h["mock_hits"][:8]})
    if h.get("commented_core"):
        findings.append({"kind": "commented_core", "severity": "low",
                         "title": f"{len(h['commented_core'])} file(s) with commented-out core logic",
                         "files": h["commented_core"][:8]})
    if h.get("todo_count", 0) > 15:
        findings.append({"kind": "tech_debt", "severity": "low",
                         "title": f"{h['todo_count']} TODO/FIXME markers"})
    return {"findings": findings}
