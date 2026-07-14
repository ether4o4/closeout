"""Read-only-by-default GitHub adapter (PAT + GitHub App).

Supports the portfolio scan via "shallow materialization": instead of full
clones, it fetches the recursive tree plus README, manifests, and a bounded
sample of source files into a temp directory so the analysis engine can run on
real content. Write operations (branch/commit/PR) exist for the Build Room but
are only invoked after explicit user approval.
"""
from __future__ import annotations

import base64
import datetime as dt
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from app.config import get_settings

settings = get_settings()

MANIFEST_NAMES = {
    "package.json", "pyproject.toml", "requirements.txt", "requirements-dev.txt",
    "Cargo.toml", "go.mod", "pom.xml", "build.gradle", "build.gradle.kts",
    "settings.gradle", "pubspec.yaml", "composer.json", "Gemfile", "Dockerfile",
    "docker-compose.yml", "docker-compose.yaml", ".env.example", ".env.sample",
    "AndroidManifest.xml", "Makefile",
}
SOURCE_EXTS = {".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs", ".java", ".kt",
               ".swift", ".dart", ".vue", ".svelte", ".rb", ".cs"}
MAX_SOURCE_FILES = 45
MAX_TREE_ENTRIES = 8000


@dataclass
class GitHubRepo:
    external_id: str
    name: str
    full_name: str
    owner: str
    description: str | None
    visibility: str
    default_branch: str
    language: str | None
    topics: list
    license: str | None
    size_kb: int
    pushed_at: str | None
    url: str
    archived: bool = False


class GitHubError(Exception):
    pass


class GitHubClient:
    def __init__(self, token: str, base_url: str | None = None):
        self._token = token
        self._base = (base_url or settings.github_api_base).rstrip("/")
        self._client = httpx.Client(
            base_url=self._base,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "CLOSEOUT",
            },
            timeout=30.0,
        )

    def close(self):
        self._client.close()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

    # --- low level ---
    def _get(self, path: str, params: dict | None = None, retries: int = 3):
        for attempt in range(retries):
            resp = self._client.get(path, params=params)
            if resp.status_code == 403 and "rate limit" in resp.text.lower():
                reset = resp.headers.get("x-ratelimit-reset")
                wait = max(1, int(reset) - int(time.time())) if reset else 2 ** attempt
                time.sleep(min(wait, 30))
                continue
            if resp.status_code >= 500 and attempt < retries - 1:
                time.sleep(2 ** attempt)
                continue
            if resp.status_code == 404:
                return None
            if resp.status_code >= 400:
                raise GitHubError(f"GET {path} -> {resp.status_code}: {resp.text[:200]}")
            return resp.json()
        raise GitHubError(f"GET {path} failed after {retries} retries")

    def _paginate(self, path: str, params: dict | None = None, max_pages: int = 20):
        params = dict(params or {})
        params.setdefault("per_page", 100)
        out = []
        for page in range(1, max_pages + 1):
            params["page"] = page
            batch = self._get(path, params)
            if not batch:
                break
            out.extend(batch)
            if len(batch) < params["per_page"]:
                break
        return out

    def _post(self, path: str, json_body: dict):
        resp = self._client.post(path, json=json_body)
        if resp.status_code >= 400:
            raise GitHubError(f"POST {path} -> {resp.status_code}: {resp.text[:300]}")
        return resp.json()

    # --- identity ---
    def get_authenticated_user(self) -> dict:
        return self._get("/user") or {}

    # --- writes (only invoked after explicit user approval) ---
    def create_pull_request(self, full_name: str, *, title: str, head: str, base: str,
                            body: str = "", draft: bool = True) -> dict:
        return self._post(f"/repos/{full_name}/pulls", {
            "title": title, "head": head, "base": base, "body": body, "draft": draft,
        })

    # --- repositories ---
    def list_repositories(self, affiliation: str = "owner,collaborator") -> list[GitHubRepo]:
        raw = self._paginate("/user/repos", {"affiliation": affiliation, "sort": "pushed"})
        repos = []
        for r in raw:
            lic = (r.get("license") or {}).get("spdx_id") if r.get("license") else None
            repos.append(GitHubRepo(
                external_id=str(r["id"]),
                name=r["name"],
                full_name=r["full_name"],
                owner=(r.get("owner") or {}).get("login", ""),
                description=r.get("description"),
                visibility="private" if r.get("private") else "public",
                default_branch=r.get("default_branch", "main"),
                language=r.get("language"),
                topics=r.get("topics", []) or [],
                license=lic if lic and lic != "NOASSERTION" else None,
                size_kb=r.get("size", 0),
                pushed_at=r.get("pushed_at"),
                url=r.get("html_url", ""),
                archived=bool(r.get("archived")),
            ))
        return repos

    def get_readme(self, full_name: str) -> str | None:
        data = self._get(f"/repos/{full_name}/readme")
        if not data:
            return None
        try:
            return base64.b64decode(data.get("content", "")).decode("utf-8", errors="ignore")
        except (ValueError, TypeError):
            return None

    def get_file(self, full_name: str, path: str, ref: str | None = None) -> str | None:
        data = self._get(f"/repos/{full_name}/contents/{path}", {"ref": ref} if ref else None)
        if not data or isinstance(data, list):
            return None
        try:
            return base64.b64decode(data.get("content", "")).decode("utf-8", errors="ignore")
        except (ValueError, TypeError):
            return None

    def get_tree(self, full_name: str, ref: str) -> list[dict]:
        data = self._get(f"/repos/{full_name}/git/trees/{ref}", {"recursive": "1"})
        if not data:
            return []
        return [t for t in data.get("tree", []) if t.get("type") == "blob"][:MAX_TREE_ENTRIES]

    def list_commits(self, full_name: str, per_page: int = 30) -> list[dict]:
        raw = self._get(f"/repos/{full_name}/commits", {"per_page": per_page}) or []
        out = []
        for c in raw:
            commit = c.get("commit", {})
            out.append({
                "sha": c.get("sha", "")[:40],
                "author": (commit.get("author") or {}).get("name"),
                "message": (commit.get("message") or "")[:2000],
                "committed_at": (commit.get("author") or {}).get("date"),
            })
        return out

    def list_branches(self, full_name: str) -> list[dict]:
        raw = self._paginate(f"/repos/{full_name}/branches", max_pages=5)
        return [{"name": b["name"], "is_protected": b.get("protected", False),
                 "head_sha": (b.get("commit") or {}).get("sha", "")[:40]} for b in raw]

    def list_pull_requests(self, full_name: str) -> list[dict]:
        raw = self._paginate(f"/repos/{full_name}/pulls", {"state": "all"}, max_pages=5)
        return [{
            "number": p["number"], "title": p.get("title"), "state": p.get("state"),
            "author": (p.get("user") or {}).get("login"), "is_draft": p.get("draft", False),
            "head_ref": (p.get("head") or {}).get("ref"), "base_ref": (p.get("base") or {}).get("ref"),
            "url": p.get("html_url"), "merged_at": p.get("merged_at"),
        } for p in raw]

    def list_issues(self, full_name: str) -> list[dict]:
        raw = self._paginate(f"/repos/{full_name}/issues", {"state": "all"}, max_pages=5)
        out = []
        for i in raw:
            if i.get("pull_request"):
                continue  # issues endpoint includes PRs
            labels = [l["name"] if isinstance(l, dict) else l for l in i.get("labels", [])]
            critical = any(k in " ".join(labels).lower() for k in ("critical", "security", "blocker", "urgent"))
            out.append({"number": i["number"], "title": i.get("title"), "state": i.get("state"),
                        "labels": labels, "is_critical": critical, "url": i.get("html_url")})
        return out

    def list_releases(self, full_name: str) -> list[dict]:
        raw = self._get(f"/repos/{full_name}/releases", {"per_page": 30}) or []
        return [{
            "tag": r.get("tag_name", ""), "name": r.get("name"),
            "is_draft": r.get("draft", False), "is_prerelease": r.get("prerelease", False),
            "asset_count": len(r.get("assets", [])), "has_assets": bool(r.get("assets")),
            "published_at": r.get("published_at"), "url": r.get("html_url"),
        } for r in raw]

    def list_workflows(self, full_name: str) -> list[dict]:
        data = self._get(f"/repos/{full_name}/actions/workflows") or {}
        workflows = []
        for w in data.get("workflows", []):
            runs = self._get(f"/repos/{full_name}/actions/workflows/{w['id']}/runs", {"per_page": 1}) or {}
            latest = (runs.get("workflow_runs") or [{}])[0] if runs.get("workflow_runs") else {}
            workflows.append({
                "name": w.get("name"), "path": w.get("path"),
                "last_status": latest.get("conclusion") or latest.get("status") or "unknown",
                "last_run_at": latest.get("updated_at"),
            })
        return workflows

    def get_languages(self, full_name: str) -> dict:
        return self._get(f"/repos/{full_name}/languages") or {}

    # --- shallow materialization for analysis ---
    def materialize_repo(self, full_name: str, ref: str, dest: Path) -> dict:
        """Fetch README + manifests + a sample of source files into dest.

        Returns a small summary (files_written, truncated). Enough for the
        analysis engine to compute languages, frameworks, security, and honesty
        signals without a full clone.
        """
        dest.mkdir(parents=True, exist_ok=True)
        tree = self.get_tree(full_name, ref)
        files_written = 0
        source_written = 0
        truncated = False

        # Always fetch README
        readme = self.get_readme(full_name)
        if readme:
            (dest / "README.md").write_text(readme, encoding="utf-8")
            files_written += 1

        for entry in tree:
            path = entry.get("path", "")
            base = path.rsplit("/", 1)[-1]
            ext = ("." + base.rsplit(".", 1)[-1]) if "." in base else ""
            is_manifest = base in MANIFEST_NAMES or ".github/workflows/" in path
            is_source = ext in SOURCE_EXTS
            if not (is_manifest or is_source):
                continue
            if is_source and source_written >= MAX_SOURCE_FILES:
                truncated = True
                continue
            if entry.get("size", 0) > 300_000:
                continue
            content = self.get_file(full_name, path, ref)
            if content is None:
                continue
            target = dest / path
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
                files_written += 1
                if is_source:
                    source_written += 1
            except OSError:
                continue
        return {"files_written": files_written, "source_sampled": source_written, "truncated": truncated}


# ---- GitHub App installation token (secondary auth path) ---------------------

def _rs256_jwt(app_id: str, private_key_pem: str) -> str:
    """Mint a short-lived RS256 JWT for GitHub App auth using cryptography."""
    import json

    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding

    def b64(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

    now = int(time.time())
    header = {"alg": "RS256", "typ": "JWT"}
    payload = {"iat": now - 60, "exp": now + 600, "iss": app_id}
    signing_input = f"{b64(json.dumps(header).encode())}.{b64(json.dumps(payload).encode())}".encode()
    key = serialization.load_pem_private_key(private_key_pem.encode(), password=None)
    signature = key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    return f"{signing_input.decode()}.{b64(signature)}"


def get_installation_token(app_id: str, private_key_pem: str, installation_id: str | None = None) -> str:
    jwt_token = _rs256_jwt(app_id, private_key_pem)
    headers = {"Authorization": f"Bearer {jwt_token}", "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "CLOSEOUT"}
    with httpx.Client(base_url=settings.github_api_base, headers=headers, timeout=30.0) as c:
        if not installation_id:
            insts = c.get("/app/installations").json()
            if not insts:
                raise GitHubError("No installations for this GitHub App")
            installation_id = str(insts[0]["id"])
        resp = c.post(f"/app/installations/{installation_id}/access_tokens")
        if resp.status_code >= 400:
            raise GitHubError(f"installation token: {resp.status_code} {resp.text[:200]}")
        return resp.json()["token"]


def parse_iso(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    try:
        return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
