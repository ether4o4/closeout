"""GitHub adapter tests using recorded HTTP fixtures (respx-mocked)."""
import base64
from pathlib import Path

import respx
from httpx import Response

from app.adapters.github import GitHubClient


def _b64(s: str) -> str:
    return base64.b64encode(s.encode()).decode()


REPOS_FIXTURE = [
    {
        "id": 101, "name": "aurora-notes", "full_name": "octo/aurora-notes",
        "owner": {"login": "octo"}, "description": "notes app", "private": True,
        "default_branch": "main", "language": "TypeScript", "topics": ["notes"],
        "license": {"spdx_id": "MIT"}, "size": 1200, "pushed_at": "2024-05-01T00:00:00Z",
        "html_url": "https://github.com/octo/aurora-notes", "archived": False,
    },
    {
        "id": 102, "name": "weather-cli", "full_name": "octo/weather-cli",
        "owner": {"login": "octo"}, "description": None, "private": False,
        "default_branch": "main", "language": "Python", "topics": [],
        "license": None, "size": 200, "pushed_at": "2023-01-01T00:00:00Z",
        "html_url": "https://github.com/octo/weather-cli", "archived": False,
    },
]


@respx.mock
def test_list_repositories_parses_fixture():
    respx.get(url__regex=r".*/user/repos.*").mock(return_value=Response(200, json=REPOS_FIXTURE))
    with GitHubClient("tok") as gh:
        repos = gh.list_repositories()
    assert len(repos) == 2
    a = repos[0]
    assert a.full_name == "octo/aurora-notes"
    assert a.visibility == "private"
    assert a.license == "MIT"
    assert repos[1].visibility == "public"
    assert repos[1].license is None


@respx.mock
def test_materialize_repo_writes_real_files(tmp_path: Path):
    full = "octo/aurora-notes"
    tree = {
        "tree": [
            {"path": "package.json", "type": "blob", "size": 120},
            {"path": "src/index.ts", "type": "blob", "size": 80},
            {"path": "src/big.bin", "type": "blob", "size": 999999},  # skipped (not source/manifest)
        ]
    }
    respx.get(url__regex=rf".*/repos/{full}/git/trees/.*").mock(return_value=Response(200, json=tree))
    respx.get(url__regex=rf".*/repos/{full}/readme").mock(
        return_value=Response(200, json={"content": _b64("# Aurora\n\nNotes app.")}))
    respx.get(url__regex=rf".*/repos/{full}/contents/package.json").mock(
        return_value=Response(200, json={"content": _b64('{"name":"aurora-notes","dependencies":{"react":"18"}}')}))
    respx.get(url__regex=rf".*/repos/{full}/contents/src/index.ts").mock(
        return_value=Response(200, json={"content": _b64("export const x = 1;")}))

    dest = tmp_path / "mat"
    with GitHubClient("tok") as gh:
        summary = gh.materialize_repo(full, "main", dest)

    assert (dest / "README.md").exists()
    assert (dest / "package.json").exists()
    assert (dest / "src/index.ts").exists()
    assert summary["files_written"] >= 3


@respx.mock
def test_get_readme_decodes_base64():
    respx.get(url__regex=r".*/repos/octo/x/readme").mock(
        return_value=Response(200, json={"content": _b64("hello readme")}))
    with GitHubClient("tok") as gh:
        assert gh.get_readme("octo/x") == "hello readme"


@respx.mock
def test_404_returns_none_not_error():
    respx.get(url__regex=r".*/repos/octo/missing/readme").mock(return_value=Response(404, json={}))
    with GitHubClient("tok") as gh:
        assert gh.get_readme("octo/missing") is None
