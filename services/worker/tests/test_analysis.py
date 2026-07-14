import json
from pathlib import Path

from app.engines.analysis import analyze_path


def _write(root: Path, rel: str, content: str):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")


def test_analyze_node_project(tmp_path: Path):
    _write(tmp_path, "package.json", json.dumps({
        "name": "demo", "version": "0.1.0",
        "scripts": {"dev": "next dev", "build": "next build"},
        "dependencies": {"next": "14", "react": "18"},
        "devDependencies": {"jest": "29", "tailwindcss": "3"},
    }))
    _write(tmp_path, "README.md", "# Demo\n\nA demo app.\n\n## Features\n- Real-time sync\n- Offline mode\n\n## Install\n```\nnpm install\nnpm run dev\n```\n")
    _write(tmp_path, "src/index.tsx", "export const App = () => <div>hi</div>\n" * 30)
    _write(tmp_path, "src/api/sync.ts", "export function sync(){return true}\n" * 20)
    _write(tmp_path, "tests/sync.test.ts", "test('sync', () => { expect(true).toBe(true) })\n")
    _write(tmp_path, "Dockerfile", "FROM node:20\n")
    _write(tmp_path, "LICENSE", "MIT License\n")
    _write(tmp_path, ".env.example", "API_KEY=\n")

    a = analyze_path(tmp_path)
    assert a.primary_language == "TypeScript"
    assert "Next.js" in a.frameworks
    assert "React" in a.frameworks
    assert a.has_ci is False
    assert a.has_tests is True
    assert a.has_dockerfile is True
    assert a.has_license is True
    assert a.license == "MIT"
    assert a.has_env_example is True
    assert a.readme["present"] is True
    assert "Real-time sync" in a.readme["claims"]
    assert a.readme["has_install"] is True
    assert a.entrypoints  # src/index.tsx detected
    assert a.fingerprints["hash_set"]


def test_analyze_detects_committed_secret(tmp_path: Path):
    _write(tmp_path, "app.py", "AWS_KEY = 'AKIAIOSFODNN7EXAMPLE'\n")
    a = analyze_path(tmp_path)
    assert any(s["kind"] in ("credential", "security") for s in a.security)


def test_analyze_flags_placeholder_and_mock(tmp_path: Path):
    _write(tmp_path, "src/pages/soon.tsx", "export default () => <div>Coming soon TODO</div>")
    _write(tmp_path, "src/data.ts", "// mock data\nexport const users = [] // placeholder\n")
    a = analyze_path(tmp_path)
    assert a.honesty_signals["placeholder_pages"] or a.honesty_signals["mock_hits"]


def test_empty_directory_is_safe(tmp_path: Path):
    a = analyze_path(tmp_path)
    assert a.file_count == 0
    assert a.readme["present"] is False
