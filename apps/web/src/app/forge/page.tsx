"use client";
import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useApp } from "@/components/AppProvider";
import { api, ApiError } from "@/lib/api";
import type { RepoSummary } from "@/lib/types";
import { Empty, Loading, Pill } from "@/components/ui";
import { Icon } from "@/components/icons";

interface Target {
  id: string;
  label: string;
}

const FALLBACK_TARGETS: Target[] = [
  { id: "claude_code", label: "Claude Code" },
  { id: "codex", label: "Codex" },
  { id: "copilot", label: "Copilot" },
  { id: "terminal", label: "Terminal" },
  { id: "ui", label: "UI agent" },
];

// What a forged prompt carries — surfaced so the user knows this is an
// execution-ready brief, not a summary.
const INCLUDES: string[] = [
  "verified state",
  "constraints",
  "decisions to preserve",
  "tests",
  "acceptance criteria",
  "forbidden shortcuts",
];

function slug(s: string): string {
  return s
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "") || "prompt";
}

export default function ForgePage() {
  const { demo } = useApp();
  const [repos, setRepos] = useState<RepoSummary[] | null>(null);
  const [targets, setTargets] = useState<Target[]>(FALLBACK_TARGETS);

  const [repoId, setRepoId] = useState("");
  const [objective, setObjective] = useState("");
  const [target, setTarget] = useState("claude_code");

  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [result, setResult] = useState<{ target?: string; prompt: string } | null>(null);
  const [copied, setCopied] = useState(false);

  // Read ?repo= from the URL once, on mount (avoid useSearchParams — it breaks next build).
  useEffect(() => {
    const p = new URLSearchParams(window.location.search);
    const r = p.get("repo");
    if (r) setRepoId(r);
  }, []);

  const load = useCallback(async () => {
    try {
      const [list, tgt] = await Promise.all([
        api.get<RepoSummary[]>(`/portfolio/repos?demo=${demo}`),
        api.get<any>("/prompt-forge/targets").catch(() => null),
      ]);
      const ts: Target[] =
        tgt && Array.isArray(tgt.targets) && tgt.targets.length
          ? tgt.targets.map((t: any) => ({ id: String(t.id), label: String(t.label || t.id) }))
          : FALLBACK_TARGETS;
      setTargets(ts);
      setTarget((cur: string) => (cur && ts.some((t: Target) => t.id === cur) ? cur : ts[0].id));
      setRepos(list || []);
      if (list && list.length) {
        setRepoId((cur: string) => cur || String(list[0].id));
      }
    } catch {
      setRepos([]);
    }
  }, [demo]);

  useEffect(() => {
    setRepos(null);
    setResult(null);
    setErr("");
    load();
  }, [load]);

  const activeRepo = useMemo(
    () => (repos || []).find((r: RepoSummary) => String(r.id) === repoId) || null,
    [repos, repoId],
  );

  async function generate(e: React.FormEvent) {
    e.preventDefault();
    if (!repoId) {
      setErr("Select a repository first.");
      return;
    }
    setBusy(true);
    setErr("");
    try {
      const res = await api.post<any>("/prompt-forge", {
        repository_id: Number(repoId),
        objective: objective.trim(),
        target,
      });
      setResult({ target: res?.target, prompt: String(res?.prompt || "") });
      setCopied(false);
    } catch (ex) {
      if (ex instanceof ApiError) {
        setErr(ex.status === 423 ? "Unlock the vault in Settings" : ex.message);
      } else {
        setErr("Could not forge the prompt.");
      }
    } finally {
      setBusy(false);
    }
  }

  async function copyPrompt() {
    if (!result?.prompt) return;
    try {
      await navigator.clipboard.writeText(result.prompt);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      setErr("Clipboard unavailable in this context.");
    }
  }

  function downloadPrompt() {
    if (!result?.prompt) return;
    const blob = new Blob([result.prompt], { type: "text/markdown" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${slug(activeRepo?.name || "prompt")}-${slug(result.target || target)}.md`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  if (repos === null) return <Loading label="Opening the Prompt Forge…" />;

  if (repos.length === 0) {
    return (
      <Empty
        title="No repositories to forge from"
        hint={
          demo
            ? "The demonstration workspace has no repositories yet."
            : "Import a source and run a scan from the Sources tab, or switch to Demo to explore with sample data."
        }
      />
    );
  }

  const targetLabel = (id?: string): string =>
    targets.find((t: Target) => t.id === id)?.label || id || "";

  return (
    <div className="grid" style={{ gap: 20 }}>
      {/* Header */}
      <section className="card" style={{ padding: 24, borderColor: "var(--sep-strong)" }}>
        <div className="row" style={{ gap: 10, color: "var(--cobalt)" }}>
          <Icon name="forge" size={18} />
          <span className="eyebrow" style={{ color: "var(--cobalt)" }}>Prompt Forge</span>
        </div>
        <h1 className="h-hero" style={{ marginTop: 10 }}>
          Turn a project into an execution-ready prompt
        </h1>
        <p className="muted" style={{ marginTop: 12, maxWidth: 680, fontSize: 14.5 }}>
          The Forge compiles the verified state of a repository into a brief a coding agent can act on directly —
          not a summary. Pick a project, name an objective (or let it use the top completion-plan step), choose a
          target, and generate.
        </p>
        <div className="row wrap" style={{ gap: 8, marginTop: 16 }}>
          {INCLUDES.map((label: string) => (
            <Pill key={label} tone="pill-muted">
              {label}
            </Pill>
          ))}
        </div>
      </section>

      {/* Form */}
      <section className="card">
        <div className="eyebrow">Compose</div>
        <form onSubmit={generate} style={{ marginTop: 12 }}>
          <div className="grid g2" style={{ gap: 12 }}>
            <label className="field">
              <span className="lab">Repository</span>
              <select
                className="select"
                value={repoId}
                onChange={(e: React.ChangeEvent<HTMLSelectElement>) => setRepoId(e.target.value)}
              >
                {(repos || []).map((r: RepoSummary) => (
                  <option key={r.id} value={String(r.id)}>
                    {r.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span className="lab">Target agent</span>
              <select
                className="select"
                value={target}
                onChange={(e: React.ChangeEvent<HTMLSelectElement>) => setTarget(e.target.value)}
              >
                {targets.map((t: Target) => (
                  <option key={t.id} value={t.id}>
                    {t.label}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <label className="field" style={{ marginTop: 12 }}>
            <span className="lab">Objective (optional)</span>
            <textarea
              className="input"
              rows={4}
              placeholder="Leave blank to use the top completion-plan step."
              value={objective}
              onChange={(e: React.ChangeEvent<HTMLTextAreaElement>) => setObjective(e.target.value)}
              style={{ resize: "vertical", fontFamily: "inherit" }}
            />
          </label>

          {err && (
            <div className="dim" style={{ color: "var(--red)", fontSize: 13, marginTop: 12 }}>
              {err}
            </div>
          )}

          <div className="row wrap" style={{ gap: 10, marginTop: 16 }}>
            <button type="submit" className="btn btn-primary" disabled={busy || !repoId}>
              {busy ? "Forging…" : "Generate prompt"}
            </button>
            {activeRepo && (
              <Link href={`/portfolio/${activeRepo.id}`} className="btn btn-ghost">
                Open dossier →
              </Link>
            )}
          </div>
        </form>
      </section>

      {/* Output */}
      {result && (
        <section className="card">
          <div className="between" style={{ alignItems: "flex-start" }}>
            <div>
              <div className="eyebrow" style={{ color: "var(--emerald)" }}>Forged prompt</div>
              <div className="row wrap" style={{ gap: 8, marginTop: 8 }}>
                {activeRepo && <Pill tone="pill-cobalt">{activeRepo.name}</Pill>}
                <Pill tone="pill-amber">{targetLabel(result.target || target)}</Pill>
              </div>
            </div>
            <div className="row" style={{ gap: 8 }}>
              <button type="button" className="btn btn-sm" onClick={copyPrompt} disabled={!result.prompt}>
                {copied ? "Copied" : "Copy"}
              </button>
              <button type="button" className="btn btn-sm btn-ghost" onClick={downloadPrompt} disabled={!result.prompt}>
                Download .md
              </button>
            </div>
          </div>

          <p className="dim" style={{ fontSize: 12.5, marginTop: 12, maxWidth: 720, lineHeight: 1.6 }}>
            An execution-ready prompt — hand it to the target agent as-is. It carries verified state, constraints,
            decisions to preserve, tests, acceptance criteria, and forbidden shortcuts.
          </p>

          {result.prompt ? (
            <pre className="terminal" style={{ marginTop: 12, whiteSpace: "pre-wrap", wordBreak: "break-word" }}>
              {result.prompt}
            </pre>
          ) : (
            <div className="dim" style={{ fontSize: 13, marginTop: 12 }}>
              The Forge returned an empty prompt.
            </div>
          )}
        </section>
      )}
    </div>
  );
}
