from app.engines.family import detect_families


def _repo(rid, name, deps, structure, hashes, readme_desc="", claims=None, ship=50, platforms=None, lang="TypeScript"):
    return {
        "id": rid, "name": name, "primary_language": lang, "ship_score": ship,
        "last_commit_at": f"2024-0{rid}-01", "platforms": platforms or ["web"],
        "description": readme_desc,
        "analysis": {
            "dependencies": deps, "frameworks": [], "primary_language": lang,
            "readme": {"description": readme_desc, "claims": claims or []},
            "fingerprints": {"structure": structure, "hash_set": hashes},
            "top_level": structure, "platforms": platforms or ["web"],
        },
    }


def test_rewrites_grouped_into_family():
    repos = [
        _repo(1, "notes-app", ["react", "express", "pg"], ["src", "server", "package.json"],
              ["h1", "h2", "h3", "h4"], "A note taking app with sync", ["sync", "markdown"], ship=70),
        _repo(2, "notes-app-v2", ["react", "express", "pg", "redux"], ["src", "server", "package.json"],
              ["h1", "h2", "h5"], "Note taking app, rewritten", ["sync", "markdown", "tags"], ship=55),
        _repo(3, "weather-cli", ["click", "requests"], ["weather", "setup.py"],
              ["z1", "z2"], "A command line weather tool", ["forecast"], ship=40, platforms=["cli/library"], lang="Python"),
    ]
    families = detect_families(repos)
    assert len(families) == 1
    fam = families[0]
    assert set(fam.member_ids) == {1, 2}
    # canonical is the stronger implementation
    assert fam.canonical_repository_id == 1
    # every member link carries evidence
    for m in fam.members:
        assert m.evidence
    # the weaker rewrite is flagged as superseded
    superseded = [m for m in fam.members if m.superseded_by_id]
    assert any(m.repository_id == 2 for m in superseded)


def test_copied_files_link_even_with_different_names():
    shared = ["a", "b", "c", "d", "e", "f"]
    repos = [
        _repo(1, "alpha", ["lodash"], ["lib"], shared, "Shared library alpha"),
        _repo(2, "totally-different", ["lodash"], ["lib"], shared, "Some other thing"),
    ]
    families = detect_families(repos)
    assert len(families) == 1
    assert set(families[0].member_ids) == {1, 2}


def test_unrelated_repos_not_grouped():
    repos = [
        _repo(1, "weather-cli", ["click"], ["weather"], ["a"], "Weather tool", platforms=["cli/library"]),
        _repo(2, "photo-editor", ["electron", "sharp"], ["renderer"], ["z"], "Desktop photo editor", platforms=["desktop"]),
    ]
    families = detect_families(repos)
    assert families == []
