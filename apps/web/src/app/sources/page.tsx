"use client";
import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useApp } from "@/components/AppProvider";
import { api, streamSSE, ApiError } from "@/lib/api";
import { Empty, Loading, Pill } from "@/components/ui";
import { Icon } from "@/components/icons";

// Kinds that carry a scannable repository (everything else is document import).
const SCANNABLE = ["github_app", "github_pat", "local_git", "zip_upload"];
// Kinds whose connect form is a multi-file document import.
const DOC_KINDS = [
  "chatgpt_export",
  "documents",
  "project_notes",
  "google_drive",
  "gmail",
  "calendar",
];

// The scan pipeline, described for the operator.
const SCAN_STAGES: { name: string; detail: string }[] = [
  { name: "Discovering repositories", detail: "enumerate repos reachable through this source" },
  { name: "Reading manifests", detail: "parse package/build manifests and lockfiles" },
  { name: "Detecting frameworks", detail: "infer languages, frameworks and platforms" },
  { name: "Comparing docs vs code", detail: "check that claims match what is actually implemented" },
  { name: "Detecting families", detail: "group related repositories and forks" },
  { name: "Scoring", detail: "compute ship-readiness for each project" },
  { name: "Recommending", detail: "rank what to finish next" },
];

const CONN_TONE: Record<string, string> = {
  connected: "pill-emerald",
  ready: "pill-emerald",
  syncing: "pill-cobalt",
  running: "pill-cobalt",
  error: "pill-red",
  failed: "pill-red",
};

function connTone(status: string): string {
  return CONN_TONE[status] || "pill-muted";
}

interface ErrInfo {
  msg: string;
  vault: boolean;
}

function readErr(e: unknown, vaultMsg: string): ErrInfo {
  if (e instanceof ApiError) {
    if (e.status === 423) return { msg: vaultMsg, vault: true };
    return { msg: e.message, vault: false };
  }
  return { msg: "Something went wrong", vault: false };
}

function fmtTime(v?: string | null): string {
  if (!v) return "never";
  const d = new Date(v);
  if (isNaN(d.getTime())) return String(v);
  return d.toLocaleString();
}

function VaultNote() {
  return (
    <span>
      {" "}
      <Link href="/settings" className="btn btn-ghost btn-sm" style={{ verticalAlign: "middle" }}>
        <Icon name="unlock" size={14} /> Open Settings
      </Link>
    </span>
  );
}

export default function SourcesPage() {
  const { vaultUnlocked, refreshVault } = useApp();

  const [kinds, setKinds] = useState<any[] | null>(null);
  const [conns, setConns] = useState<any[] | null>(null);
  const [demo, setDemo] = useState<{ enabled: boolean; repositories: number } | null>(null);
  const [loading, setLoading] = useState(true);

  // Demo workspace
  const [demoBusy, setDemoBusy] = useState<"" | "enable" | "reset">("");

  // Connect form (only one kind open at a time)
  const [openKind, setOpenKind] = useState<string>("");
  const [name, setName] = useState("");
  const [token, setToken] = useState("");
  const [path, setPath] = useState("");
  const [zipFile, setZipFile] = useState<File | null>(null);
  const [docFiles, setDocFiles] = useState<FileList | null>(null);
  const [formBusy, setFormBusy] = useState(false);
  const [formErr, setFormErr] = useState<ErrInfo | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  // Per-connection action errors
  const [connErr, setConnErr] = useState<ErrInfo | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);

  // Scan progress
  const [scan, setScan] = useState<{ connId: number; runId: number } | null>(null);
  const [run, setRun] = useState<any | null>(null);

  // --- data loaders -------------------------------------------------------
  const loadConns = useCallback(async () => {
    try {
      const [c, d] = await Promise.all([
        api.get<any[]>("/sources"),
        api.get<any>("/demo/status"),
      ]);
      setConns(Array.isArray(c) ? c : []);
      setDemo({ enabled: !!d?.enabled, repositories: d?.repositories ?? 0 });
    } catch {
      setConns([]);
      setDemo({ enabled: false, repositories: 0 });
    }
  }, []);

  useEffect(() => {
    setLoading(true);
    Promise.all([api.get<any>("/sources/kinds").catch(() => ({ sources: [] })), loadConns()])
      .then(([k]) => setKinds(Array.isArray(k?.sources) ? k.sources : []))
      .catch(() => setKinds([]))
      .finally(() => setLoading(false));
  }, [loadConns]);

  // Live scan stream.
  useEffect(() => {
    if (!scan) return;
    setRun(null);
    const unsub = streamSSE(
      `/sources/sync/${scan.runId}/stream`,
      (d: any) => setRun(d),
      () => {
        // Refresh connection list once the run settles.
        loadConns();
      },
    );
    return unsub;
  }, [scan?.runId, loadConns]);

  // --- demo workspace -----------------------------------------------------
  async function enableDemo() {
    setDemoBusy("enable");
    try {
      await api.post("/demo/enable");
      await loadConns();
    } catch {
      /* surfaced by reload */
    } finally {
      setDemoBusy("");
    }
  }

  async function resetDemo() {
    setDemoBusy("reset");
    try {
      await api.post("/demo/reset");
      await loadConns();
    } catch {
      /* surfaced by reload */
    } finally {
      setDemoBusy("");
    }
  }

  // --- connect form -------------------------------------------------------
  function openForm(kind: string) {
    if (openKind === kind) {
      setOpenKind("");
      return;
    }
    setOpenKind(kind);
    setName("");
    setToken("");
    setPath("");
    setZipFile(null);
    setDocFiles(null);
    setFormErr(null);
    if (fileRef.current) fileRef.current.value = "";
  }

  async function submitForm(e: React.FormEvent) {
    e.preventDefault();
    setFormErr(null);
    const nm = name.trim();
    if (!nm && openKind !== "zip_upload" && !DOC_KINDS.includes(openKind)) {
      setFormErr({ msg: "Give this connection a name.", vault: false });
      return;
    }
    setFormBusy(true);
    try {
      if (openKind === "github_pat") {
        if (!token.trim()) throw new ApiError(0, "Paste a personal access token.");
        await api.post("/sources", { kind: "github_pat", name: nm, token: token.trim(), read_only: true });
      } else if (openKind === "github_app") {
        await api.post("/sources", { kind: "github_app", name: nm, read_only: true });
      } else if (openKind === "local_git") {
        if (!path.trim()) throw new ApiError(0, "Enter a path on this host.");
        await api.post("/sources", { kind: "local_git", name: nm, path: path.trim() });
      } else if (openKind === "zip_upload") {
        if (!zipFile) throw new ApiError(0, "Choose a .zip archive to upload.");
        const fd = new FormData();
        fd.append("name", nm || zipFile.name.replace(/\.zip$/i, ""));
        fd.append("file", zipFile);
        await api.postForm("/sources/upload/repo", fd);
      } else if (DOC_KINDS.includes(openKind)) {
        if (!docFiles || docFiles.length === 0) throw new ApiError(0, "Choose at least one file to import.");
        const fd = new FormData();
        fd.append("kind", openKind);
        Array.from(docFiles).forEach((f: File) => fd.append("files", f));
        await api.postForm("/sources/upload/documents", fd);
      }
      setOpenKind("");
      setName("");
      setToken("");
      setPath("");
      setZipFile(null);
      setDocFiles(null);
      if (fileRef.current) fileRef.current.value = "";
      await Promise.all([loadConns(), refreshVault()]);
    } catch (ex) {
      if (ex instanceof ApiError && ex.status === 0) {
        setFormErr({ msg: ex.message, vault: false });
      } else {
        setFormErr(readErr(ex, "Unlock the vault in Settings before storing a credential"));
      }
    } finally {
      setFormBusy(false);
    }
  }

  // --- connection actions -------------------------------------------------
  async function startScan(id: number) {
    setConnErr(null);
    setBusyId(id);
    try {
      const r = await api.post<any>(`/sources/${id}/scan`);
      setScan({ connId: id, runId: r?.id });
    } catch (ex) {
      setConnErr(readErr(ex, "Unlock the vault in Settings before scanning GitHub."));
    } finally {
      setBusyId(null);
    }
  }

  async function removeConn(id: number) {
    setConnErr(null);
    setBusyId(id);
    try {
      await api.del(`/sources/${id}`);
      if (scan?.connId === id) {
        setScan(null);
        setRun(null);
      }
      await loadConns();
    } catch (ex) {
      setConnErr(readErr(ex, "Unlock the vault in Settings."));
    } finally {
      setBusyId(null);
    }
  }

  // --- render -------------------------------------------------------------
  if (loading) return <Loading label="Loading sources…" />;

  return (
    <div className="grid" style={{ gap: 20 }}>
      {/* Header */}
      <div>
        <div className="eyebrow row" style={{ gap: 8, color: "var(--cobalt)" }}>
          <Icon name="sources" size={16} /> Connect &amp; scan
        </div>
        <h1 className="h-hero" style={{ marginTop: 6 }}>Sources</h1>
        <p className="muted" style={{ marginTop: 10, maxWidth: 720, fontSize: 14.5 }}>
          Point CLOSEOUT at where your work lives — GitHub, a local folder, an archive, or exported
          conversations and documents — then run a scan to build your portfolio. GitHub access is
          read-only by default.
        </p>
      </div>

      {/* Demonstration workspace */}
      <section className="card" style={{ borderColor: "var(--sep-strong)" }}>
        <div className="between wrap" style={{ gap: 12, alignItems: "flex-start" }}>
          <div style={{ minWidth: 0 }}>
            <div className="eyebrow" style={{ color: "var(--amber)" }}>Demonstration workspace</div>
            <p className="muted" style={{ marginTop: 8, fontSize: 13.5, maxWidth: 560 }}>
              Isolated sample data — clearly labeled and never mixed with your live sources. Enable it to
              explore every screen with realistic repositories, then reset when you are done.
            </p>
            {demo?.enabled && (
              <div className="row wrap" style={{ gap: 8, marginTop: 12 }}>
                <span className="demo-ribbon">DEMONSTRATION DATA</span>
                <Pill tone="pill-cobalt">
                  {demo.repositories} {demo.repositories === 1 ? "repository" : "repositories"}
                </Pill>
              </div>
            )}
          </div>
          <div className="row wrap" style={{ gap: 8 }}>
            {!demo?.enabled ? (
              <button className="btn btn-primary" onClick={enableDemo} disabled={demoBusy !== ""}>
                {demoBusy === "enable" ? (
                  <span className="row" style={{ gap: 8 }}>
                    <span className="spinner" /> Building sample data…
                  </span>
                ) : (
                  "Enable demo workspace"
                )}
              </button>
            ) : (
              <button className="btn btn-danger" onClick={resetDemo} disabled={demoBusy !== ""}>
                {demoBusy === "reset" ? "Resetting…" : "Reset"}
              </button>
            )}
          </div>
        </div>
        {!demo?.enabled && demoBusy === "enable" && (
          <p className="dim" style={{ fontSize: 12, marginTop: 12 }}>
            This takes a few seconds — seeding repositories, families and scores.
          </p>
        )}
      </section>

      {/* Source cards */}
      <section className="grid" style={{ gap: 12 }}>
        <div className="section-title">Connect a source</div>
        {!vaultUnlocked && (
          <p className="dim" style={{ fontSize: 12.5 }}>
            Storing a GitHub token requires an unlocked vault.
            <VaultNote />
          </p>
        )}
        {kinds && kinds.length > 0 ? (
          <div className="grid g3" style={{ gap: 12 }}>
            {kinds.map((k: any) => {
              const active = openKind === k.kind;
              const isGithub = k.kind === "github_app" || k.kind === "github_pat";
              return (
                <button
                  key={k.kind}
                  className="card card-hover"
                  onClick={() => openForm(k.kind)}
                  style={{
                    textAlign: "left",
                    cursor: "pointer",
                    color: "inherit",
                    borderColor: active ? "var(--cobalt)" : undefined,
                  }}
                >
                  <div className="between" style={{ alignItems: "flex-start", gap: 8 }}>
                    <div style={{ fontSize: 14.5, fontWeight: 600 }}>{k.title}</div>
                    <span className="dim" style={{ fontSize: 18, lineHeight: 1 }}>{active ? "−" : "+"}</span>
                  </div>
                  <p className="muted" style={{ marginTop: 6, fontSize: 12.5, lineHeight: 1.5 }}>{k.desc}</p>
                  {isGithub && (
                    <div style={{ marginTop: 10 }}>
                      <Pill tone="pill-muted">read-only by default</Pill>
                    </div>
                  )}
                </button>
              );
            })}
          </div>
        ) : (
          <Empty title="No source types available" hint="The server did not return any connectable source kinds." />
        )}

        {/* Inline connect form for the selected kind */}
        {openKind && (
          <section className="card solid" style={{ borderColor: "var(--cobalt)" }}>
            <div className="between">
              <div className="eyebrow" style={{ color: "var(--cobalt)" }}>
                Connect · {kinds?.find((k: any) => k.kind === openKind)?.title || openKind}
              </div>
              <button className="btn btn-ghost btn-sm" type="button" onClick={() => setOpenKind("")}>
                Cancel
              </button>
            </div>

            <form onSubmit={submitForm} style={{ marginTop: 12 }}>
              {/* Name — used by every credential/repo connection */}
              {openKind !== "zip_upload" && !DOC_KINDS.includes(openKind) && (
                <label className="field">
                  <span className="lab">Connection name</span>
                  <input
                    className="input"
                    placeholder="e.g. My GitHub"
                    value={name}
                    onChange={(e: React.ChangeEvent<HTMLInputElement>) => setName(e.target.value)}
                  />
                </label>
              )}

              {openKind === "github_pat" && (
                <label className="field" style={{ marginTop: 12 }}>
                  <span className="lab">Personal access token</span>
                  <input
                    className="input"
                    type="password"
                    autoComplete="off"
                    placeholder="ghp_…  (read-only scopes)"
                    value={token}
                    onChange={(e: React.ChangeEvent<HTMLInputElement>) => setToken(e.target.value)}
                  />
                </label>
              )}

              {openKind === "github_app" && (
                <p className="dim" style={{ fontSize: 12.5, marginTop: 10 }}>
                  Installs a read-only GitHub App connection. Complete the install flow after connecting.
                </p>
              )}

              {openKind === "local_git" && (
                <label className="field" style={{ marginTop: 12 }}>
                  <span className="lab">Path on this host</span>
                  <input
                    className="input mono"
                    placeholder="/home/you/projects/my-repo"
                    value={path}
                    onChange={(e: React.ChangeEvent<HTMLInputElement>) => setPath(e.target.value)}
                  />
                </label>
              )}

              {openKind === "zip_upload" && (
                <>
                  <label className="field">
                    <span className="lab">Name (optional)</span>
                    <input
                      className="input"
                      placeholder="defaults to the archive name"
                      value={name}
                      onChange={(e: React.ChangeEvent<HTMLInputElement>) => setName(e.target.value)}
                    />
                  </label>
                  <label className="field" style={{ marginTop: 12 }}>
                    <span className="lab">Repository archive (.zip)</span>
                    <input
                      ref={fileRef}
                      className="input"
                      type="file"
                      accept=".zip"
                      onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                        setZipFile(e.target.files && e.target.files[0] ? e.target.files[0] : null)
                      }
                    />
                  </label>
                </>
              )}

              {DOC_KINDS.includes(openKind) && (
                <label className="field">
                  <span className="lab">Files to import</span>
                  <input
                    ref={fileRef}
                    className="input"
                    type="file"
                    multiple
                    onChange={(e: React.ChangeEvent<HTMLInputElement>) => setDocFiles(e.target.files)}
                  />
                  <span className="dim" style={{ fontSize: 12, marginTop: 6 }}>
                    Multiple files allowed. ZIP exports are unpacked automatically.
                  </span>
                </label>
              )}

              {formErr && (
                <div className="err" style={{ marginTop: 12, fontSize: 12.5 }}>
                  {formErr.msg}
                  {formErr.vault && <VaultNote />}
                </div>
              )}

              <div className="row" style={{ marginTop: 16 }}>
                <button type="submit" className="btn btn-primary" disabled={formBusy}>
                  {formBusy ? "Connecting…" : "Connect"}
                </button>
              </div>
            </form>
          </section>
        )}
      </section>

      {/* Connections */}
      <section className="card">
        <div className="between">
          <div className="section-title">Connections</div>
          <button className="btn btn-ghost btn-sm" onClick={() => loadConns()}>
            Reload
          </button>
        </div>

        {connErr && (
          <div className="err" style={{ marginTop: 10, fontSize: 12.5 }}>
            {connErr.msg}
            {connErr.vault && <VaultNote />}
          </div>
        )}

        {!conns || conns.length === 0 ? (
          <p className="dim" style={{ fontSize: 13, marginTop: 12 }}>
            No connections yet. Connect a source above, or enable the demonstration workspace to explore
            with sample data.
          </p>
        ) : (
          <div style={{ marginTop: 6 }}>
            {conns.map((c: any) => {
              const canScan = SCANNABLE.includes(c.kind);
              const scanning = scan?.connId === c.id;
              return (
                <div key={c.id} className="list-row" style={{ alignItems: "flex-start" }}>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div className="row wrap" style={{ gap: 8, alignItems: "center" }}>
                      <span style={{ fontSize: 14, fontWeight: 560 }}>{c.name}</span>
                      <Pill tone="pill-muted">{String(c.kind).replace(/_/g, " ")}</Pill>
                      <Pill tone={connTone(c.status)}>{c.status}</Pill>
                      {c.read_only && <Pill tone="pill-cobalt">read-only</Pill>}
                      {c.is_demo && <span className="demo-ribbon">DEMO</span>}
                    </div>
                    <div className="dim" style={{ fontSize: 12, marginTop: 4 }}>
                      Last synced: {fmtTime(c.last_synced_at)}
                    </div>
                  </div>
                  <div className="row wrap" style={{ gap: 8 }}>
                    {canScan && (
                      <button
                        className="btn btn-sm btn-primary"
                        disabled={busyId === c.id || scanning}
                        onClick={() => startScan(c.id)}
                      >
                        {busyId === c.id ? "Starting…" : scanning ? "Scanning…" : "Scan"}
                      </button>
                    )}
                    <button
                      className="btn btn-sm btn-danger"
                      disabled={busyId === c.id}
                      onClick={() => removeConn(c.id)}
                    >
                      Delete
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Scan progress */}
      {scan && (
        <section className="card" style={{ borderColor: "var(--sep-strong)" }}>
          <div className="between wrap" style={{ gap: 10, alignItems: "flex-start" }}>
            <div>
              <div className="eyebrow" style={{ color: "var(--cobalt)" }}>Scan in progress</div>
              <div className="row wrap" style={{ gap: 8, marginTop: 8, alignItems: "center" }}>
                <Pill tone={connTone(run?.status || "running")}>{run?.status || "starting"}</Pill>
                {run?.stage && <span style={{ fontSize: 13.5, fontWeight: 560 }}>{run.stage}</span>}
              </div>
            </div>
            <button
              className="btn btn-ghost btn-sm"
              onClick={() => {
                setScan(null);
                setRun(null);
              }}
            >
              Close
            </button>
          </div>

          <div style={{ marginTop: 14 }}>
            <div className="between" style={{ marginBottom: 6 }}>
              <span className="dim" style={{ fontSize: 12 }}>Progress</span>
              <span className="mono dim" style={{ fontSize: 12 }}>{run?.progress ?? 0}%</span>
            </div>
            <div className="scorebar">
              <span
                style={{
                  width: `${Math.max(0, Math.min(100, run?.progress ?? 0))}%`,
                  background: "var(--cobalt)",
                }}
              />
            </div>
          </div>

          <div className="row wrap" style={{ gap: 8, marginTop: 12 }}>
            <Pill tone="pill-emerald">{run?.repositories_found ?? 0} repositories found</Pill>
          </div>

          {/* Live stage list from the server, if provided */}
          {Array.isArray(run?.stages) && run.stages.length > 0 && (
            <div style={{ marginTop: 16 }}>
              {run.stages.map((s: any, i: number) => {
                const done = !!s.done;
                const active = !done && s.name === run?.stage;
                return (
                  <div key={i} className="list-row" style={{ gap: 10 }}>
                    <span className={`stage-dot ${done ? "done" : active ? "active" : ""}`} />
                    <span style={{ flex: 1, fontSize: 13.5, color: done ? "var(--text-1)" : "var(--text-0)" }}>
                      {s.name}
                    </span>
                    {done && <Pill tone="pill-emerald">done</Pill>}
                    {active && <Pill tone="pill-cobalt">running</Pill>}
                  </div>
                );
              })}
            </div>
          )}

          {run?.status === "failed" && run?.error && (
            <div className="err" style={{ marginTop: 14, fontSize: 12.5 }}>
              {run.error}
            </div>
          )}

          {run?.status === "succeeded" && (
            <div className="card solid" style={{ marginTop: 16, borderColor: "var(--emerald)" }}>
              <div className="between wrap" style={{ gap: 10, alignItems: "center" }}>
                <div>
                  <div className="eyebrow" style={{ color: "var(--emerald)" }}>Scan complete</div>
                  <p className="muted" style={{ marginTop: 6, fontSize: 13 }}>
                    Your portfolio is built. Head to Today to see what to ship next.
                  </p>
                </div>
                <Link href="/" className="btn btn-primary">
                  Go to Today →
                </Link>
              </div>
            </div>
          )}
        </section>
      )}

      {/* What a scan does */}
      <section className="card">
        <div className="section-title">What a scan does</div>
        <p className="muted" style={{ marginTop: 8, fontSize: 13, maxWidth: 720 }}>
          Each scan walks the same pipeline, turning raw sources into a ranked, evidence-backed portfolio.
        </p>
        <div className="grid" style={{ gap: 0, marginTop: 12 }}>
          {SCAN_STAGES.map((s: { name: string; detail: string }, i: number) => (
            <div key={s.name} className="list-row" style={{ gap: 12 }}>
              <span className="mono dim" style={{ fontSize: 12, width: 20, flexShrink: 0 }}>{i + 1}</span>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontSize: 13.5, fontWeight: 560 }}>{s.name}</div>
                <div className="dim" style={{ fontSize: 12 }}>{s.detail}</div>
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
