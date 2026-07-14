"use client";
import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useApp } from "@/components/AppProvider";
import { api, streamSSE, ApiError } from "@/lib/api";
import type { RepoSummary, Job } from "@/lib/types";
import { DiffView, Empty, Loading, Pill, SeverityPill } from "@/components/ui";
import { Icon } from "@/components/icons";

type LogLine = { ordinal: number; stream: string; line: string };

const MODES: { value: string; label: string; write: boolean }[] = [
  { value: "analyze", label: "Analyze — static, host-safe", write: false },
  { value: "prepare_patch", label: "Prepare patch", write: false },
  { value: "commit", label: "Commit (write · approval)", write: true },
  { value: "push", label: "Push (write · approval)", write: true },
  { value: "open_pr", label: "Open PR (write · approval)", write: true },
  { value: "build_rc", label: "Build RC (write · approval)", write: true },
];

const STATUS_TONE: Record<string, string> = {
  queued: "pill-muted",
  running: "pill-cobalt",
  succeeded: "pill-emerald",
  failed: "pill-red",
  awaiting_approval: "pill-amber",
  cancelled: "pill-muted",
};

function statusTone(s: string): string {
  return STATUS_TONE[s] || "pill-muted";
}

function streamClass(s: string): string {
  if (s === "system" || s === "sys") return "sys";
  if (s === "stderr" || s === "err") return "err";
  return "out";
}

function isWriteMode(mode: string): boolean {
  return MODES.some((m: { value: string; write: boolean }) => m.value === mode && m.write);
}

function errMsg(e: unknown): string {
  if (e instanceof ApiError) return e.status === 423 ? "Unlock the vault in Settings" : e.message;
  return "Something went wrong";
}

export default function BuildRoomPage() {
  const { demo } = useApp();

  const [repos, setRepos] = useState<RepoSummary[] | null>(null);
  const [jobs, setJobs] = useState<Job[] | null>(null);

  // New-job form
  const [repoId, setRepoId] = useState<string>("");
  const [branch, setBranch] = useState<string>("");
  const [mode, setMode] = useState<string>("analyze");
  const [objective, setObjective] = useState<string>("");
  const [command, setCommand] = useState<string>("");
  const [network, setNetwork] = useState<boolean>(false);
  const [modelRole, setModelRole] = useState<string>("");
  const [submitting, setSubmitting] = useState(false);
  const [formErr, setFormErr] = useState<string>("");

  // Selection + detail
  const [sel, setSel] = useState<Job | null>(null);
  const [logs, setLogs] = useState<LogLine[]>([]);
  const [patches, setPatches] = useState<{ patches: any[]; tests: any[] } | null>(null);
  const [actionErr, setActionErr] = useState<string>("");
  const [actionBusy, setActionBusy] = useState(false);

  const termRef = useRef<HTMLDivElement>(null);

  // --- data loaders -------------------------------------------------------
  const refreshJob = useCallback(async (id: number) => {
    try {
      const j = await api.get<Job>(`/jobs/${id}`);
      setSel((prev: Job | null) => (prev && prev.id === j.id ? j : prev));
      setJobs((prev: Job[] | null) => (prev ? prev.map((x: Job) => (x.id === j.id ? j : x)) : prev));
    } catch {
      /* keep last known state */
    }
  }, []);

  const refreshLogs = useCallback(async (id: number) => {
    try {
      const res = await api.get<any>(`/jobs/${id}/logs`);
      const arr: any[] = Array.isArray(res) ? res : res?.logs || res?.lines || [];
      setLogs(
        arr.map((l: any, i: number) => ({
          ordinal: l?.ordinal ?? i,
          stream: l?.stream ?? "stdout",
          line: l?.line ?? l?.text ?? "",
        })),
      );
    } catch {
      /* leave streamed logs in place */
    }
  }, []);

  const refreshPatches = useCallback(async (id: number) => {
    try {
      const res = await api.get<any>(`/jobs/${id}/patches`);
      setPatches({ patches: res?.patches || [], tests: res?.tests || [] });
    } catch {
      setPatches(null);
    }
  }, []);

  const loadJobs = useCallback(async () => {
    try {
      const qs = new URLSearchParams({ demo: String(demo) });
      if (repoId) qs.set("repository_id", repoId);
      const list = await api.get<Job[]>(`/jobs?${qs.toString()}`);
      setJobs(list);
    } catch {
      setJobs([]);
    }
  }, [demo, repoId]);

  // Read ?repo= once on mount (must not use useSearchParams).
  useEffect(() => {
    const p = new URLSearchParams(window.location.search);
    const r = p.get("repo");
    if (r) setRepoId(r);
  }, []);

  // Load repositories for the selector; default to first if none chosen.
  useEffect(() => {
    setRepos(null);
    api
      .get<RepoSummary[]>(`/portfolio/repos?demo=${demo}`)
      .then((list: RepoSummary[]) => {
        setRepos(list);
        setRepoId((prev: string) => prev || (list[0] ? String(list[0].id) : ""));
      })
      .catch(() => setRepos([]));
  }, [demo]);

  // Load the job list whenever scope / repo changes.
  useEffect(() => {
    setJobs(null);
    loadJobs();
  }, [loadJobs]);

  // On selecting a job: reset log buffer, hydrate via fallback + patches.
  useEffect(() => {
    if (!sel) return;
    setLogs([]);
    setActionErr("");
    refreshLogs(sel.id);
    refreshPatches(sel.id);
  }, [sel?.id, refreshLogs, refreshPatches]);

  // Live SSE log stream while the job is active.
  useEffect(() => {
    if (!sel) return;
    if (sel.status !== "running" && sel.status !== "queued") return;
    const id = sel.id;
    const unsub = streamSSE(
      `/jobs/${id}/stream`,
      (d: any) => {
        setLogs((prev: LogLine[]) => {
          const ord = d?.ordinal ?? prev.length;
          if (d?.ordinal != null && prev.some((l: LogLine) => l.ordinal === ord)) return prev;
          return [...prev, { ordinal: ord, stream: d?.stream ?? "stdout", line: d?.line ?? String(d ?? "") }];
        });
      },
      () => {
        refreshJob(id);
        refreshPatches(id);
      },
    );
    return unsub;
  }, [sel?.id, sel?.status, refreshJob, refreshPatches]);

  // Poll the selected job ~every 1.5s while it is active.
  useEffect(() => {
    if (!sel) return;
    if (sel.status !== "running" && sel.status !== "queued") return;
    const id = sel.id;
    const t = setInterval(() => refreshJob(id), 1500);
    return () => clearInterval(t);
  }, [sel?.id, sel?.status, refreshJob]);

  // Keep the terminal scrolled to the newest line.
  useEffect(() => {
    const el = termRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [logs]);

  // --- mutations ----------------------------------------------------------
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setFormErr("");
    if (!repoId) {
      setFormErr("Choose a repository first.");
      return;
    }
    setSubmitting(true);
    try {
      const body: any = {
        repository_id: Number(repoId),
        mode,
        network,
      };
      if (branch.trim()) body.branch = branch.trim();
      if (objective.trim()) body.objective = objective.trim();
      if (command.trim()) body.command = command.trim();
      if (modelRole.trim()) body.model_role = modelRole.trim();
      const job = await api.post<Job>("/jobs", body);
      await loadJobs();
      setSel(job);
    } catch (e) {
      setFormErr(errMsg(e));
    } finally {
      setSubmitting(false);
    }
  }

  async function runAction(fn: () => Promise<any>) {
    if (!sel) return;
    setActionErr("");
    setActionBusy(true);
    const id = sel.id;
    try {
      await fn();
      await refreshJob(id);
      await refreshPatches(id);
      await loadJobs();
    } catch (e) {
      setActionErr(errMsg(e));
    } finally {
      setActionBusy(false);
    }
  }

  async function approvePatch(pid: number) {
    if (!sel) return;
    setActionErr("");
    setActionBusy(true);
    const id = sel.id;
    try {
      await api.post(`/patches/${pid}/approve`);
      await refreshPatches(id);
      await refreshJob(id);
    } catch (e) {
      setActionErr(errMsg(e));
    } finally {
      setActionBusy(false);
    }
  }

  // --- render -------------------------------------------------------------
  if (repos === null) return <Loading label="Opening the Build Room…" />;

  if (repos.length === 0) {
    return (
      <Empty
        title="No repositories to build"
        hint={
          demo
            ? "The demonstration workspace has no repositories yet."
            : "Connect a source and run a scan from the Sources tab, or switch to Demo to explore with sample data."
        }
      />
    );
  }

  const canApprove = !!sel && sel.status === "awaiting_approval";
  const canCancel = !!sel && ["queued", "running", "awaiting_approval"].includes(sel.status);
  const isLive = !!sel && (sel.status === "running" || sel.status === "queued");

  return (
    <div className="grid" style={{ gap: 20 }}>
      {/* Header */}
      <div className="between wrap" style={{ gap: 12, alignItems: "flex-end" }}>
        <div>
          <div className="eyebrow row" style={{ gap: 8, color: "var(--cobalt)" }}>
            <Icon name="build" size={16} /> Controlled execution
          </div>
          <h1 className="h-hero" style={{ marginTop: 6 }}>Build Room</h1>
        </div>
      </div>

      {/* Sandbox guarantees */}
      <div className="dim" style={{ fontSize: 12.5, lineHeight: 1.6, maxWidth: 760 }}>
        Runs in an isolated container. Repo code never executes on the host. CPU/memory/time/network limits enforced.
        <span className="mono"> analyze</span> mode is host-safe static analysis.
      </div>

      <div className="grid g2" style={{ gap: 20 }}>
        {/* New job */}
        <section className="card">
          <div className="eyebrow">New job</div>
          <form onSubmit={submit} style={{ marginTop: 12 }}>
            <div className="grid g2" style={{ gap: 12 }}>
              <label className="field">
                <span className="lab">Repository</span>
                <select
                  className="select"
                  value={repoId}
                  onChange={(e: React.ChangeEvent<HTMLSelectElement>) => setRepoId(e.target.value)}
                >
                  {repos.map((r: RepoSummary) => (
                    <option key={r.id} value={String(r.id)}>
                      {r.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                <span className="lab">Branch</span>
                <input
                  className="input"
                  placeholder="main"
                  value={branch}
                  onChange={(e: React.ChangeEvent<HTMLInputElement>) => setBranch(e.target.value)}
                />
              </label>
            </div>

            <div className="grid g2" style={{ gap: 12, marginTop: 12 }}>
              <label className="field">
                <span className="lab">Mode</span>
                <select
                  className="select"
                  value={mode}
                  onChange={(e: React.ChangeEvent<HTMLSelectElement>) => setMode(e.target.value)}
                >
                  {MODES.map((m: { value: string; label: string }) => (
                    <option key={m.value} value={m.value}>
                      {m.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                <span className="lab">Model role (optional)</span>
                <input
                  className="input"
                  placeholder="e.g. implementer"
                  value={modelRole}
                  onChange={(e: React.ChangeEvent<HTMLInputElement>) => setModelRole(e.target.value)}
                />
              </label>
            </div>

            <div className="dim" style={{ fontSize: 12, marginTop: 8 }}>
              {isWriteMode(mode)
                ? "This is a write mode — it will pause at awaiting_approval and only run once you approve it."
                : "commit, push, open_pr and build_rc are write actions and require explicit approval before they run."}
            </div>

            <label className="field" style={{ marginTop: 12 }}>
              <span className="lab">Objective</span>
              <input
                className="input"
                placeholder="What should this job accomplish?"
                value={objective}
                onChange={(e: React.ChangeEvent<HTMLInputElement>) => setObjective(e.target.value)}
              />
            </label>

            <label className="field" style={{ marginTop: 12 }}>
              <span className="lab">Command</span>
              <input
                className="input"
                placeholder="e.g. npm test  /  pytest -q"
                value={command}
                onChange={(e: React.ChangeEvent<HTMLInputElement>) => setCommand(e.target.value)}
              />
            </label>

            <label className="row" style={{ gap: 8, marginTop: 14, cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={network}
                onChange={(e: React.ChangeEvent<HTMLInputElement>) => setNetwork(e.target.checked)}
              />
              <span style={{ fontSize: 13 }}>Restricted network (off by default)</span>
            </label>

            {formErr && (
              <div className="err" style={{ marginTop: 12, fontSize: 12.5 }}>
                {formErr}
              </div>
            )}

            <div className="row" style={{ marginTop: 16 }}>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? "Queuing…" : "Queue job"}
              </button>
            </div>
          </form>
        </section>

        {/* Job list */}
        <section className="card">
          <div className="between">
            <div className="eyebrow">Jobs</div>
            <button className="btn btn-ghost btn-sm" onClick={() => loadJobs()}>
              Reload
            </button>
          </div>
          {jobs === null ? (
            <Loading label="Loading jobs…" />
          ) : jobs.length === 0 ? (
            <p className="dim" style={{ fontSize: 13, marginTop: 12 }}>
              No jobs yet for this repository. Queue one on the left.
            </p>
          ) : (
            <div style={{ marginTop: 6 }}>
              {jobs.map((j: Job) => (
                <button
                  key={j.id}
                  className="list-row"
                  onClick={() => setSel(j)}
                  style={{
                    width: "100%",
                    background: "transparent",
                    border: "none",
                    borderBottom: "1px solid var(--sep)",
                    textAlign: "left",
                    cursor: "pointer",
                    color: "inherit",
                  }}
                >
                  {(j.status === "running" || j.status === "queued") && (
                    <span className={`stage-dot ${j.status === "running" ? "active" : ""}`} />
                  )}
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div className="row wrap" style={{ gap: 8 }}>
                      <span className="mono dim" style={{ fontSize: 12 }}>#{j.id}</span>
                      <span style={{ fontSize: 13.5, fontWeight: 560 }}>{j.mode}</span>
                    </div>
                    {j.objective && (
                      <div
                        className="dim"
                        style={{ fontSize: 12, marginTop: 3, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}
                      >
                        {j.objective}
                      </div>
                    )}
                  </div>
                  <Pill tone={statusTone(j.status)}>{j.status.replace(/_/g, " ")}</Pill>
                </button>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* Selected job detail */}
      {!sel ? (
        <Empty title="No job selected" hint="Choose a job from the list to watch its output, or queue a new one." />
      ) : (
        <section className="card" style={{ padding: 20, borderColor: "var(--sep-strong)" }}>
          <div className="between wrap" style={{ gap: 12, alignItems: "flex-start" }}>
            <div style={{ minWidth: 0 }}>
              <div className="row wrap" style={{ gap: 8, alignItems: "center" }}>
                <span className="mono dim" style={{ fontSize: 12 }}>job #{sel.id}</span>
                <Pill tone={statusTone(sel.status)}>{sel.status.replace(/_/g, " ")}</Pill>
                <Pill tone="pill-muted">{sel.mode}</Pill>
                {isLive && <span className="row" style={{ gap: 6, color: "var(--cobalt)", fontSize: 12 }}><span className="stage-dot active" /> live</span>}
              </div>
              {sel.objective && (
                <div style={{ marginTop: 10, fontSize: 15, fontWeight: 560 }}>{sel.objective}</div>
              )}
              {sel.command && (
                <div className="mono dim" style={{ marginTop: 6, fontSize: 12.5 }}>$ {sel.command}</div>
              )}
              {sel.error && (
                <div className="err" style={{ marginTop: 8, fontSize: 12.5 }}>{sel.error}</div>
              )}
            </div>
            <div className="row wrap" style={{ gap: 8 }}>
              {sel.repository_id != null && (
                <Link href={`/portfolio/${sel.repository_id}`} className="btn btn-ghost btn-sm">
                  Open dossier →
                </Link>
              )}
              <button
                className="btn btn-ghost btn-sm"
                onClick={() => {
                  refreshLogs(sel.id);
                  refreshJob(sel.id);
                }}
              >
                Refresh
              </button>
            </div>
          </div>

          {/* Approval gate */}
          {canApprove && (
            <div className="card solid" style={{ marginTop: 16, borderColor: "var(--amber)" }}>
              <div className="eyebrow" style={{ color: "var(--amber)" }}>Approval required</div>
              <p className="muted" style={{ marginTop: 8, fontSize: 13 }}>
                This is a gated write action ({sel.mode}). It will not touch your repository, remotes or release channel until
                you approve it. Approving runs it inside the same sandbox with the limits above.
              </p>
              <div className="row wrap" style={{ gap: 10, marginTop: 12 }}>
                <button
                  className="btn btn-primary"
                  disabled={actionBusy}
                  onClick={() => runAction(() => api.post(`/jobs/${sel.id}/approve`))}
                >
                  {actionBusy ? "Working…" : "Approve job"}
                </button>
                <button
                  className="btn btn-danger"
                  disabled={actionBusy}
                  onClick={() => runAction(() => api.post(`/jobs/${sel.id}/cancel`))}
                >
                  Cancel
                </button>
              </div>
            </div>
          )}

          {!canApprove && canCancel && (
            <div className="row" style={{ marginTop: 14 }}>
              <button
                className="btn btn-danger btn-sm"
                disabled={actionBusy}
                onClick={() => runAction(() => api.post(`/jobs/${sel.id}/cancel`))}
              >
                Cancel job
              </button>
            </div>
          )}

          {actionErr && (
            <div className="err" style={{ marginTop: 12, fontSize: 12.5 }}>
              {actionErr}
            </div>
          )}

          {/* Log stream */}
          <div className="between" style={{ marginTop: 18 }}>
            <div className="section-title">Output</div>
            <span className="mono dim" style={{ fontSize: 11.5 }}>{logs.length} lines</span>
          </div>
          <div className="terminal" ref={termRef} style={{ marginTop: 8 }}>
            {logs.length === 0 ? (
              <div className="dim">{isLive ? "Waiting for output…" : "No output recorded."}</div>
            ) : (
              logs.map((l: LogLine, i: number) => (
                <div key={i}>
                  <span className={streamClass(l.stream)}>{l.line || " "}</span>
                </div>
              ))
            )}
          </div>

          {/* Changed files + security findings */}
          <div className="grid g2" style={{ gap: 16, marginTop: 18 }}>
            <div>
              <div className="section-title">Changed files</div>
              {sel.changed_files && sel.changed_files.length > 0 ? (
                <div style={{ marginTop: 8 }}>
                  {sel.changed_files.map((f: string, i: number) => (
                    <div key={i} className="mono" style={{ fontSize: 12.5, padding: "4px 0", color: "var(--text-1)" }}>
                      {f}
                    </div>
                  ))}
                </div>
              ) : (
                <p className="dim" style={{ fontSize: 12.5, marginTop: 8 }}>None.</p>
              )}
            </div>
            <div>
              <div className="section-title" style={{ color: "var(--red)" }}>Security findings</div>
              {sel.security_findings && sel.security_findings.length > 0 ? (
                <div style={{ marginTop: 8 }}>
                  {sel.security_findings.map((s: any, i: number) => (
                    <div key={i} className="list-row">
                      <SeverityPill severity={s?.severity || "low"} />
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <div style={{ fontSize: 13 }}>{s?.title || s?.message || s?.rule || "finding"}</div>
                        {s?.path && <div className="dim mono" style={{ fontSize: 11.5 }}>{s.path}</div>}
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="dim" style={{ fontSize: 12.5, marginTop: 8 }}>None reported.</p>
              )}
            </div>
          </div>

          {/* Patches */}
          <div className="section-title" style={{ marginTop: 20 }}>Patches</div>
          {!patches || patches.patches.length === 0 ? (
            <p className="dim" style={{ fontSize: 12.5, marginTop: 8 }}>
              No patches produced. prepare_patch and write modes generate diffs here.
            </p>
          ) : (
            <div className="grid" style={{ gap: 14, marginTop: 10 }}>
              {patches.patches.map((p: any, i: number) => {
                const adds = p?.additions ?? p?.adds ?? 0;
                const dels = p?.deletions ?? p?.dels ?? 0;
                const files = p?.files_changed ?? (Array.isArray(p?.files) ? p.files.length : 0);
                return (
                  <div key={p?.id ?? i} className="card solid">
                    <div className="between wrap" style={{ gap: 10, alignItems: "flex-start" }}>
                      <div style={{ minWidth: 0, flex: 1 }}>
                        <div style={{ fontSize: 14, fontWeight: 560 }}>{p?.summary || `Patch ${p?.id ?? i + 1}`}</div>
                        <div className="row wrap mono" style={{ gap: 10, marginTop: 6, fontSize: 12 }}>
                          <span className="dim">{files} {files === 1 ? "file" : "files"}</span>
                          <span style={{ color: "var(--emerald)" }}>+{adds}</span>
                          <span style={{ color: "var(--red)" }}>-{dels}</span>
                        </div>
                      </div>
                      {p?.approved ? (
                        <Pill tone="pill-emerald">approved</Pill>
                      ) : (
                        <button
                          className="btn btn-primary btn-sm"
                          disabled={actionBusy}
                          onClick={() => approvePatch(p?.id)}
                        >
                          Approve patch
                        </button>
                      )}
                    </div>
                    {p?.diff && (
                      <div style={{ marginTop: 10 }}>
                        <DiffView diff={p.diff} />
                      </div>
                    )}
                  </div>
                );
              })}

              {patches.tests && patches.tests.length > 0 && (
                <div className="card solid">
                  <div className="eyebrow">Tests</div>
                  <div style={{ marginTop: 8 }}>
                    {patches.tests.map((t: any, i: number) => {
                      const passed = t?.passed ?? t?.status === "passed" ?? t?.ok;
                      return (
                        <div key={i} className="list-row">
                          <Pill tone={passed ? "pill-emerald" : "pill-red"}>{passed ? "passed" : "failed"}</Pill>
                          <div style={{ flex: 1, minWidth: 0 }}>
                            <div className="mono" style={{ fontSize: 12.5 }}>{t?.name || t?.id || `test ${i + 1}`}</div>
                            {t?.detail && <div className="dim" style={{ fontSize: 11.5 }}>{t.detail}</div>}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
