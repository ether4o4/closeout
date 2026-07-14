from app.engines.claims import classify_claims
from app.models.enums import ClaimStatus, FeatureTruth


def _analysis(claims, files, deps=None, honesty=None, platforms=None):
    return {
        "readme": {"present": True, "length": 900, "claims": claims},
        "fingerprints": {"file_hashes": {f: "h" for f in files}},
        "top_level": [],
        "dependencies": deps or [],
        "frameworks": [],
        "platforms": platforms or ["web"],
        "honesty_signals": honesty or {"mock_hits": [], "empty_handlers": [], "placeholder_pages": []},
    }


def test_docs_only_claim_when_no_code():
    res = classify_claims(_analysis(["End-to-end encryption"], files=["src/ui/home.tsx"]))
    claim = res["claims"][0]
    assert claim["truth"] == FeatureTruth.DOCS_ONLY
    assert claim["claim_status"] == ClaimStatus.UNSUPPORTED


def test_verified_when_code_and_tests_present():
    res = classify_claims(_analysis(
        ["Authentication with sessions"],
        files=["src/api/authentication.py", "tests/test_authentication.py"],
    ))
    claim = res["claims"][0]
    assert claim["truth"] == FeatureTruth.VERIFIED_WORKING
    assert claim["claim_status"] == ClaimStatus.VERIFIED


def test_interface_only_when_ui_but_no_logic():
    res = classify_claims(_analysis(
        ["Billing dashboard"],
        files=["src/components/billing.tsx", "src/pages/billing.tsx"],
    ))
    claim = res["claims"][0]
    assert claim["truth"] == FeatureTruth.INTERFACE_ONLY


def test_mock_marker_downgrades_to_partial():
    res = classify_claims(_analysis(
        ["Payments integration"],
        files=["src/api/payments.py"],
        honesty={"mock_hits": ["src/api/payments.py"], "empty_handlers": [], "placeholder_pages": []},
    ))
    assert res["claims"][0]["truth"] == FeatureTruth.PARTIAL


def test_claim_gap_and_honesty_summary():
    res = classify_claims(_analysis(
        ["Feature A backend", "Feature B ghost"],
        files=["src/api/feature_a.py"],
        honesty={"mock_hits": [], "empty_handlers": ["src/ui/x.tsx"], "placeholder_pages": [], "todo_count": 20},
    ))
    assert 0.0 <= res["claim_gap"] <= 1.0
    assert res["claim_gap"] > 0  # one unsupported claim raises the gap
    kinds = {f["kind"] for f in res["honesty"]["findings"]}
    assert "unwired_actions" in kinds
