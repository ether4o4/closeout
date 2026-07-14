from app.engines.scoring import DEFAULT_SHIP_WEIGHTS, DIMENSIONS, compute_scores


def _base_analysis(**over):
    a = {
        "build_systems": ["npm"], "has_dockerfile": True, "has_ci": True,
        "has_tests": True, "test_frameworks": ["jest"], "test_file_count": 8,
        "entrypoints": ["src/index.ts"], "primary_workflow_present": True,
        "loc": 4200, "file_count": 120, "frameworks": ["Next.js"],
        "platforms": ["web"], "dependencies": ["next", "react"],
        "has_license": True, "has_env_example": True,
        "readme": {"present": True, "length": 1800, "has_install": True, "claims": ["auth", "sync"]},
        "install": {"has_install_docs": True, "reproducible": True},
        "security": [], "honesty_signals": {"mock_hits": [], "todo_count": 2, "empty_handlers": [], "placeholder_pages": []},
    }
    a.update(over)
    return a


def _meta(**over):
    m = {"build_status": "passing", "test_status": "passing", "last_commit_days": 10,
         "open_critical_issues": 0, "has_release_artifact": True, "release_count": 1, "claim_gap": 0.1}
    m.update(over)
    return m


def test_scores_in_range_and_components_present():
    res = compute_scores(_base_analysis(), _meta())
    for dim in DIMENSIONS:
        assert 0 <= res.dimensions[dim] <= 100
    assert 0 <= res.ship_score <= 100
    assert res.ship_score > 60  # a healthy project should score well
    assert len(res.components) > 20
    # components for a dimension sum (approximately) to that dimension score
    build_components = [c for c in res.components if c["dimension"] == "buildability"]
    assert abs(sum(c["contribution"] for c in build_components) - res.dimensions["buildability"]) < 0.5


def test_security_findings_tank_security_score():
    good = compute_scores(_base_analysis(), _meta())
    bad_analysis = _base_analysis(security=[
        {"kind": "credential", "severity": "critical", "title": "private key", "path": "x.py", "line": 3}
    ])
    bad = compute_scores(bad_analysis, _meta())
    assert bad.dimensions["security_readiness"] < good.dimensions["security_readiness"]
    assert bad.dimensions["security_readiness"] < 60


def test_claim_gap_reduces_functional_completeness():
    low_gap = compute_scores(_base_analysis(), _meta(claim_gap=0.0))
    high_gap = compute_scores(_base_analysis(), _meta(claim_gap=0.9))
    assert high_gap.dimensions["functional_completeness"] < low_gap.dimensions["functional_completeness"]


def test_missing_build_system_lowers_buildability():
    res = compute_scores(_base_analysis(build_systems=[], has_dockerfile=False, has_ci=False), _meta(build_status="unknown"))
    assert res.dimensions["buildability"] < 50


def test_weights_change_ship_score():
    a, m = _base_analysis(), _meta()
    default = compute_scores(a, m)
    heavy_security = {**DEFAULT_SHIP_WEIGHTS, "security_readiness": 0.9}
    tweaked = compute_scores(a, m, weights=heavy_security)
    assert tweaked.ship_score != default.ship_score


def test_idea_only_project_scores_low():
    res = compute_scores(
        {"build_systems": [], "readme": {"present": True, "length": 400, "claims": ["everything"]},
         "loc": 0, "entrypoints": [], "primary_workflow_present": False,
         "install": {"reproducible": False}, "honesty_signals": {}, "security": []},
        _meta(build_status="no_build", test_status="none", has_release_artifact=False, last_commit_days=400, claim_gap=0.9),
    )
    assert res.ship_score < 40
