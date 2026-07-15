"""Repository analysis: inspect a real directory tree and extract facts.

Everything here is deterministic and programmatic — no model calls. The output
is the evidence base that scoring, claim-verification, blocker detection, and
family grouping all build on.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

# ---- language + framework maps -------------------------------------------------

EXT_LANG = {
    ".py": "Python", ".ts": "TypeScript", ".tsx": "TypeScript", ".js": "JavaScript",
    ".jsx": "JavaScript", ".mjs": "JavaScript", ".java": "Java", ".kt": "Kotlin",
    ".kts": "Kotlin", ".swift": "Swift", ".go": "Go", ".rs": "Rust", ".rb": "Ruby",
    ".php": "PHP", ".c": "C", ".h": "C", ".cpp": "C++", ".cc": "C++", ".cs": "C#",
    ".dart": "Dart", ".vue": "Vue", ".svelte": "Svelte", ".scala": "Scala",
    ".sh": "Shell", ".sql": "SQL", ".css": "CSS", ".scss": "CSS", ".html": "HTML",
    ".md": "Markdown", ".yml": "YAML", ".yaml": "YAML", ".json": "JSON",
}
CODE_EXTS = {
    ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".java", ".kt", ".kts", ".swift",
    ".go", ".rs", ".rb", ".php", ".c", ".h", ".cpp", ".cc", ".cs", ".dart", ".vue",
    ".svelte", ".scala",
}
SKIP_DIRS = {
    ".git", "node_modules", "dist", "build", ".next", "out", ".venv", "venv",
    "__pycache__", "vendor", "target", "coverage", ".gradle", "Pods", ".idea",
    ".dart_tool", "Carthage", ".terraform", "bin", "obj", ".turbo", ".cache",
}

FRAMEWORK_HINTS = {
    # dependency substring -> framework label
    "next": "Next.js", "react-native": "React Native", "expo": "Expo",
    "react": "React", "vue": "Vue", "nuxt": "Nuxt", "svelte": "Svelte",
    "@sveltejs/kit": "SvelteKit", "solid-js": "SolidJS", "angular": "Angular",
    "express": "Express", "fastify": "Fastify", "@nestjs/core": "NestJS",
    "koa": "Koa", "electron": "Electron", "tailwindcss": "Tailwind",
    "prisma": "Prisma", "fastapi": "FastAPI", "flask": "Flask", "django": "Django",
    "streamlit": "Streamlit", "torch": "PyTorch", "tensorflow": "TensorFlow",
    "transformers": "Transformers", "langchain": "LangChain", "flutter": "Flutter",
    "spring-boot": "Spring Boot", "gin": "Gin", "actix": "Actix",
}

TEST_FRAMEWORKS = {
    "pytest": "pytest", "unittest": "unittest", "jest": "jest", "vitest": "vitest",
    "mocha": "mocha", "playwright": "playwright", "cypress": "cypress",
    "junit": "junit", "go test": "go test", "rspec": "rspec",
}

SECRET_PATTERNS = [
    ("aws_access_key", re.compile(r"AKIA[0-9A-Z]{16}"), "high"),
    ("private_key_block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"), "critical"),
    ("generic_api_key", re.compile(r"(?i)(api[_-]?key|secret|token)['\"]?\s*[:=]\s*['\"][A-Za-z0-9_\-]{24,}['\"]"), "high"),
    ("slack_token", re.compile(r"xox[baprs]-[0-9A-Za-z-]{10,}"), "high"),
    ("google_api_key", re.compile(r"AIza[0-9A-Za-z_\-]{35}"), "high"),
    ("password_assignment", re.compile(r"(?i)password['\"]?\s*[:=]\s*['\"][^'\"]{6,}['\"]"), "medium"),
]

MOCK_HINTS = re.compile(r"(?i)\b(mock|dummy|placeholder|fixture|hardcoded|fakedata|sample_response|stub)\b")
TODO_HINTS = re.compile(r"(?i)\b(todo|fixme|not implemented|notimplemented|coming soon|wip)\b")
EMPTY_HANDLER = re.compile(r"onClick=\{\s*\(\s*\)\s*=>\s*\{?\s*\}?\s*\}|onClick=\{\s*\(\)\s*=>\s*(?:null|undefined)\s*\}")

MAX_FILE_BYTES = 400_000
MAX_SCAN_FILES = 6000


@dataclass
class RepoAnalysis:
    languages: dict = field(default_factory=dict)
    primary_language: str | None = None
    loc: int = 0
    file_count: int = 0
    size_kb: int = 0
    frameworks: list = field(default_factory=list)
    platforms: list = field(default_factory=list)
    build_systems: list = field(default_factory=list)
    manifests: dict = field(default_factory=dict)
    dependencies: list = field(default_factory=list)
    has_ci: bool = False
    ci_workflows: list = field(default_factory=list)
    has_tests: bool = False
    test_frameworks: list = field(default_factory=list)
    test_file_count: int = 0
    has_dockerfile: bool = False
    has_env_example: bool = False
    has_license: bool = False
    license: str | None = None
    readme: dict = field(default_factory=dict)
    install: dict = field(default_factory=dict)
    security: list = field(default_factory=list)
    honesty_signals: dict = field(default_factory=dict)
    fingerprints: dict = field(default_factory=dict)
    entrypoints: list = field(default_factory=list)
    primary_workflow_present: bool = False
    top_level: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def _iter_files(root: Path):
    count = 0
    for p in root.rglob("*"):
        if count >= MAX_SCAN_FILES:
            break
        if p.is_dir():
            continue
        parts = set(p.relative_to(root).parts)
        if parts & SKIP_DIRS:
            continue
        count += 1
        yield p


def _read_text(p: Path) -> str:
    try:
        if p.stat().st_size > MAX_FILE_BYTES:
            return ""
        return p.read_text(encoding="utf-8", errors="ignore")
    except (OSError, ValueError):
        return ""


def _parse_package_json(text: str) -> dict:
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        return {}
    deps = {}
    deps.update(data.get("dependencies", {}) or {})
    deps.update(data.get("devDependencies", {}) or {})
    return {
        "name": data.get("name"),
        "version": data.get("version"),
        "scripts": list((data.get("scripts") or {}).keys()),
        "deps": sorted(deps.keys()),
        "raw_scripts": data.get("scripts") or {},
    }


def _parse_cargo_deps(text: str) -> set[str]:
    deps: set[str] = set()
    in_deps = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("["):
            in_deps = "dependencies" in s.lower()
            continue
        if in_deps:
            m = re.match(r"^([a-zA-Z0-9_\-]+)\s*=", s)
            if m:
                deps.add(m.group(1).lower())
    return deps


def _parse_gomod_deps(text: str) -> set[str]:
    deps: set[str] = set()
    for m in re.finditer(r"^\s*(?:require\s+)?([a-z0-9./\-]+)\s+v\d", text, re.M):
        module = m.group(1)
        deps.add(module.rstrip("/").rsplit("/", 1)[-1].lower())
    return deps


def _extract_readme_claims(text: str) -> dict:
    lines = text.splitlines()
    description = ""
    for ln in lines:
        s = ln.strip()
        if s and not s.startswith("#") and not s.startswith("!") and not s.startswith("["):
            description = s[:400]
            break
    claims: list[str] = []
    in_features = False
    for ln in lines:
        s = ln.strip()
        low = s.lower()
        if s.startswith("#"):
            in_features = any(k in low for k in ("feature", "capabilit", "what it does", "highlights"))
            continue
        if in_features and re.match(r"^[-*+]\s+", s):
            item = re.sub(r"^[-*+]\s+", "", s)
            item = re.sub(r"[*_`]", "", item)
            item = re.sub(r"^\[[ xX]\]\s*", "", item)
            if 3 < len(item) < 200:
                claims.append(item.strip())
    # de-dup preserving order
    seen = set()
    uniq = []
    for c in claims:
        k = c.lower()
        if k not in seen:
            seen.add(k)
            uniq.append(c)
    has_install = bool(re.search(r"(?i)^#{1,3}\s*(install|installation|getting started|setup|quick ?start|usage)", text, re.M))
    commands = re.findall(r"(?m)^\s*(?:\$\s*)?((?:npm|pnpm|yarn|pip|pip3|poetry|docker|docker compose|python|python3|go|cargo|make|./)\s[^\n`]+)", text)
    return {
        "present": True,
        "length": len(text),
        "description": description,
        "claims": uniq[:40],
        "has_install": has_install,
        "commands": [c.strip() for c in commands[:20]],
    }


def analyze_path(root: Path, meta: dict | None = None) -> RepoAnalysis:
    """Analyze a repository directory and return structured facts."""
    meta = meta or {}
    a = RepoAnalysis()
    lang_loc: dict[str, int] = {}
    total_bytes = 0
    deps: set[str] = set()
    file_hashes: dict[str, str] = {}
    honesty = {
        "mock_hits": [], "todo_count": 0, "empty_handlers": [],
        "commented_core": [], "placeholder_pages": [],
    }

    if not root.exists():
        return a

    a.top_level = sorted(
        p.name for p in root.iterdir()
        if p.name not in SKIP_DIRS and not p.name.startswith(".git")
    )[:60]

    for p in _iter_files(root):
        rel = str(p.relative_to(root))
        name = p.name
        ext = p.suffix.lower()
        a.file_count += 1
        try:
            total_bytes += p.stat().st_size
        except OSError:
            pass

        # --- manifests / build systems ---
        if name == "package.json" and "node_modules" not in rel:
            pkg = _parse_package_json(_read_text(p))
            if pkg:
                a.manifests["package.json"] = pkg
                deps.update(pkg.get("deps", []))
                a.build_systems.append("npm")
        elif name == "pyproject.toml":
            a.manifests["pyproject.toml"] = True
            a.build_systems.append("python")
            txt = _read_text(p)
            deps.update(re.findall(r"(?m)^\s*([a-zA-Z0-9_\-]+)\s*[>=<~]", txt))
        elif name in ("requirements.txt", "requirements-dev.txt"):
            a.build_systems.append("pip")
            for line in _read_text(p).splitlines():
                m = re.match(r"^\s*([a-zA-Z0-9_.\-]+)", line)
                if m and not line.strip().startswith("#"):
                    deps.add(m.group(1).lower())
        elif name in ("build.gradle", "build.gradle.kts", "settings.gradle"):
            a.build_systems.append("gradle")
            a.manifests["gradle"] = True
        elif name == "pom.xml":
            a.build_systems.append("maven")
        elif name == "Cargo.toml":
            a.build_systems.append("cargo")
            a.manifests["Cargo.toml"] = True
            deps.update(_parse_cargo_deps(_read_text(p)))
        elif name == "go.mod":
            a.build_systems.append("go")
            deps.update(_parse_gomod_deps(_read_text(p)))
        elif name == "pubspec.yaml":
            a.build_systems.append("flutter")
            deps.add("flutter")
        elif name == "AndroidManifest.xml":
            a.platforms.append("android")
        elif name in ("Makefile", "makefile"):
            a.build_systems.append("make")
        elif name in ("Dockerfile",) or name.startswith("Dockerfile"):
            a.has_dockerfile = True
            a.build_systems.append("docker")
        elif name in ("docker-compose.yml", "docker-compose.yaml", "compose.yaml"):
            a.has_dockerfile = True

        # --- CI ---
        if ".github/workflows" in rel.replace("\\", "/") and ext in (".yml", ".yaml"):
            a.has_ci = True
            a.ci_workflows.append(rel)
        if name in (".gitlab-ci.yml", ".circleci") or "azure-pipelines" in name:
            a.has_ci = True

        # --- docs / license / env ---
        if name.lower().startswith("readme"):
            a.readme = _extract_readme_claims(_read_text(p))
        if name.upper().startswith("LICENSE") or name.upper() == "COPYING":
            a.has_license = True
            head = _read_text(p)[:600]
            for lic in ("MIT", "Apache", "GPL", "BSD", "MPL", "ISC", "Unlicense"):
                if lic.lower() in head.lower():
                    a.license = lic
                    break
        if name in (".env.example", ".env.sample", ".env.template"):
            a.has_env_example = True
        if name == ".env":
            # committed .env is a security concern if it has real-looking values
            txt = _read_text(p)
            if re.search(r"(?m)^\s*[A-Z0-9_]+=\S+", txt):
                a.security.append({
                    "kind": "credential", "severity": "high",
                    "title": "Committed .env file with values",
                    "path": rel, "line": 1,
                })

        # --- language accounting + content scans ---
        if ext in CODE_EXTS:
            text = _read_text(p)
            if text:
                lines = text.count("\n") + 1
                lang = EXT_LANG.get(ext, ext.lstrip("."))
                lang_loc[lang] = lang_loc.get(lang, 0) + lines
                a.loc += lines

                # secret scan
                for skind, pat, sev in SECRET_PATTERNS:
                    m = pat.search(text)
                    if m:
                        line_no = text[: m.start()].count("\n") + 1
                        a.security.append({
                            "kind": "credential" if "key" in skind or "token" in skind or "private" in skind else "security",
                            "severity": sev, "title": f"Possible secret ({skind})",
                            "path": rel, "line": line_no,
                        })
                # honesty signals (only in source, not tests)
                is_test = _looks_like_test(rel)
                if not is_test:
                    if MOCK_HINTS.search(text):
                        honesty["mock_hits"].append(rel)
                    honesty["todo_count"] += len(TODO_HINTS.findall(text))
                    if EMPTY_HANDLER.search(text):
                        honesty["empty_handlers"].append(rel)
                    if _has_commented_core(text):
                        honesty["commented_core"].append(rel)
                    if _looks_like_placeholder_page(text, rel):
                        honesty["placeholder_pages"].append(rel)

                # fingerprints for a bounded set of source files
                if len(file_hashes) < 400:
                    h = hashlib.sha256(re.sub(r"\s+", "", text).encode()).hexdigest()[:16]
                    file_hashes[rel] = h

        # --- tests ---
        if _looks_like_test(rel):
            a.test_file_count += 1
            a.has_tests = True

    # frameworks / test frameworks from deps
    dep_blob = " ".join(sorted(deps))
    for hint, label in FRAMEWORK_HINTS.items():
        if hint in deps or hint in dep_blob:
            if label not in a.frameworks:
                a.frameworks.append(label)
    for hint, label in TEST_FRAMEWORKS.items():
        if hint.replace(" ", "") in dep_blob.replace(" ", "") or hint in deps:
            if label not in a.test_frameworks:
                a.test_frameworks.append(label)

    # languages
    a.languages = dict(sorted(lang_loc.items(), key=lambda kv: -kv[1]))
    if a.languages:
        a.primary_language = next(iter(a.languages))
    a.size_kb = total_bytes // 1024
    a.dependencies = sorted(deps)
    a.build_systems = sorted(set(a.build_systems))

    # platforms inference
    plats = set(a.platforms)
    if any(f in a.frameworks for f in ("Next.js", "React", "Vue", "Svelte", "SvelteKit", "Nuxt", "Angular", "SolidJS")):
        plats.add("web")
    if any(f in a.frameworks for f in ("React Native", "Expo", "Flutter")):
        plats.add("mobile")
    if "android" in a.platforms or "gradle" in a.build_systems:
        plats.add("android")
    if "Electron" in a.frameworks:
        plats.add("desktop")
    if any(f in a.frameworks for f in ("FastAPI", "Flask", "Django", "Express", "NestJS", "Fastify", "Spring Boot", "Gin")):
        plats.add("backend")
    if a.primary_language and not plats:
        plats.add("cli/library")
    a.platforms = sorted(plats)

    # entrypoints / primary workflow presence heuristic
    a.entrypoints = _detect_entrypoints(root, a)
    a.primary_workflow_present = bool(a.entrypoints) and a.loc > 200

    if not a.readme:
        a.readme = {"present": False, "length": 0, "claims": [], "has_install": False, "commands": []}
    a.install = {
        "has_install_docs": a.readme.get("has_install", False),
        "commands": a.readme.get("commands", []),
        "reproducible": a.has_dockerfile or bool(a.readme.get("commands")),
    }
    a.honesty_signals = honesty
    a.fingerprints = {
        "file_hashes": file_hashes,
        "hash_set": sorted(set(file_hashes.values())),
        "dep_set": a.dependencies,
        "structure": a.top_level,
    }
    return a


def _looks_like_test(rel: str) -> bool:
    r = rel.replace("\\", "/").lower()
    if any(seg in r.split("/") for seg in ("test", "tests", "__tests__", "spec")):
        return True
    base = r.rsplit("/", 1)[-1]
    return bool(
        re.match(r"test_.*\.py$", base)
        or re.search(r"_test\.(py|go|js|ts)$", base)
        or re.search(r"\.(test|spec)\.(js|jsx|ts|tsx)$", base)
    )


def _has_commented_core(text: str) -> bool:
    # crude: many consecutive commented-out code lines
    run = 0
    for ln in text.splitlines():
        s = ln.strip()
        if (s.startswith("//") or s.startswith("#")) and re.search(r"[=(){};]", s):
            run += 1
            if run >= 6:
                return True
        else:
            run = 0
    return False


def _looks_like_placeholder_page(text: str, rel: str) -> bool:
    r = rel.lower()
    if not (r.endswith(".tsx") or r.endswith(".jsx") or r.endswith(".vue")):
        return False
    low = text.lower()
    if len(text) < 800 and ("coming soon" in low or "under construction" in low or "todo" in low):
        return True
    return False


def _detect_entrypoints(root: Path, a: RepoAnalysis) -> list[str]:
    candidates = [
        "main.py", "app.py", "manage.py", "index.js", "index.ts", "server.js",
        "src/main.tsx", "src/index.tsx", "src/main.ts", "src/App.tsx",
        "cmd/main.go", "src/main.rs", "lib/main.dart",
    ]
    found = []
    for c in candidates:
        if (root / c).exists():
            found.append(c)
    # npm start/dev script implies an entrypoint
    pkg = a.manifests.get("package.json") or {}
    if isinstance(pkg, dict):
        scripts = pkg.get("scripts", [])
        if any(s in scripts for s in ("start", "dev", "serve")):
            found.append("package.json:scripts")
    return found[:8]
