"use client";
import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useApp } from "@/components/AppProvider";
import { api, ApiError } from "@/lib/api";
import type { RepoSummary } from "@/lib/types";
import { Drawer, Empty, Loading, Pill, ScoreBar } from "@/components/ui";
import { Icon } from "@/components/icons";

const STATUS_TONE: Record<string, string> = {
  draft: "pill-muted",
  planned: "pill-muted",
  building: "pill-amber",
  awaiting_approval: "pill-amber",
  ready: "pill-cobalt",
  approved: "pill-emerald",
  released: "pill-emerald",
  published: "pill-emerald",
  blocked: "pill-red",
  failed: "pill-red",
};

function statusTone(s?: string | null): string {
  if (!s) return "pill-muted";
  return STATUS_TONE[s] || "pill-muted";
}

function errText(e: unknown, fallback: string): string {
  if (e instanceof ApiError) return e.status === 423 ? "Unlock the vault in Settings" : e.message;
  return fallback;
}

// known_limitations / security_notes / changelog may arrive as a string or a string[].
function asList(v: any): string[] {
  if (Array.isArray(v)) return v.filter((x: any) => x != null && String(x).trim() !== "").map((x: any) => String(x));
  if (v == null || String(v).trim() === "") return [];
  return [String(v)];
}

export default function ReleasesPage() {
  const { demo } = useApp();
  const [data, setData] = useState<any>(null);
  const [repos, setRepos] = useState<RepoSummary[]>([]);

  // create form
  const [newRepo, setNewRepo] = useState("");
  const [newVersion, setNewVersion] = useState("");
  const [creating, setCreating] = useState(false);
  const [createErr, setCreateErr] = useState("");

  // detail drawer
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<any>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [chkBusy, setChkBusy] = useState<number | null>(null);
  const [approving, setApproving] = useState(false);
  const [drawerErr, setDrawerErr] = useState("");

  const load = useCallback(async () => {
    try {
      const [rel, repoList] = await Promise.all([
        api.get<any>(`/releases?demo=${demo}`),
        api.get<RepoSummary[]>(`/portfolio/repos?demo=${demo}`),
      ]);
      setData(rel || { release_candidates: [] });
      setRepos(Array.isArray(repoList) ? repoList : []);
    } catch {
      setData({ release_candidates: [] });
      setRepos([]);
    }
  }, [demo]);

  useEffect(() => {
    setData(null);
    load();
  }, [load]);

  const fetchDetail = useCallback(async (id: number) => {
    try {
      const d = await api.get<any>(`/releases/${id}`);
      setDetail(d);
    } catch {
      setDetail(null);
    }
  }, []);

  async function openDetail(id: number) {
    setSelectedId(id);
    setDetail(null);
    setDrawerErr("");
    setDetailLoading(true);
    await fetchDetail(id);
    setDetailLoading(false);
  }

  function closeDetail() {
    setSelectedId(null);
    setDetail(null);
    setDrawerErr("");
  }

  async function toggleChecklist(id: number, i: number, done: boolean) {
    setChkBusy(i);
    setDrawerErr("");
    try {
      await api.post(`/releases/${id}/checklist?index=${i}&done=${!done}`);
      await fetchDetail(id);
      await load();
    } catch (e) {
      setDrawerErr(errText(e, "Could not update the checklist"));
    } finally {
      setChkBusy(null);
    }
  }

  async function approve(id: number) {
    setApproving(true);
    setDrawerErr("");
    try {
      await api.post(`/releases/${id}/approve`);
      await fetchDetail(id);
      await load();
    } catch (e) {
      // 400 = checklist incomplete (or other validation) — surface the message inline.
      setDrawerErr(errText(e, "Could not approve the release"));
    } finally {
      setApproving(false);
    }
  }

  async function createRC(e: React.FormEvent) {
    e.preventDefault();
    if (!newRepo || !newVersion.trim()) return;
    setCreating(true);
    setCreateErr("");
    try {
      await api.post("/releases", { repository_id: Number(newRepo), version: newVersion.trim() });
      setNewVersion("");
      setNewRepo("");
      await load();
    } catch (err) {
      setCreateErr(errText(err, "Could not create the release candidate"));
    } finally {
      setCreating(false);
    }
  }

  if (data === null) return <Loading label="Loading release candidates…" />;

  const candidates: any[] = data?.release_candidates || [];

  return (
    <div className="grid" style={{ gap: 20 }}>
      {/* Header */}
      <div className="between wrap" style={{ gap: 12, alignItems: "flex-end" }}>
        <div>
          <div className="eyebrow row" style={{ gap: 8, color: "var(--cobalt)" }}>
            <Icon name="releases" size={16} /> Release Center
          </div>
          <h1 className="h-hero" style={{ marginTop: 6 }}>Releases</h1>
          <p className="muted" style={{ marginTop: 8, fontSize: 14, maxWidth: 620 }}>
            A release is not complete just because a build succeeded. Each candidate carries a checklist —
            changelog, install instructions, known limitations, and a security review — that must be cleared before approval.
          </p>
        </div>
        <div className="row wrap mono" style={{ gap: 8, color: "var(--text-3)", fontSize: 13 }}>
          <span>{candidates.length} {candidates.length === 1 ? "candidate" : "candidates"}</span>
          <span>·</span>
          <span style={{ color: "var(--emerald)" }}>
            {candidates.filter((c: any) => c.approved).length} approved
          </span>
        </div>
      </div>

      {/* Create RC */}
      <section className="card">
        <div className="eyebrow">New release candidate</div>
        <form onSubmit={createRC} className="row wrap" style={{ gap: 12, marginTop: 12, alignItems: "flex-end" }}>
          <label className="field" style={{ flex: 2, minWidth: 220 }}>
            <span className="lab">Repository</span>
            <select
              className="select"
              value={newRepo}
              onChange={(e: React.ChangeEvent<HTMLSelectElement>) => setNewRepo(e.target.value)}
            >
              <option value="">Select a repository…</option>
              {repos.map((r: RepoSummary) => (
                <option key={r.id} value={r.id}>{r.name}</option>
              ))}
            </select>
          </label>
          <label className="field" style={{ flex: 1, minWidth: 140 }}>
            <span className="lab">Version</span>
            <input
              className="input"
              placeholder="1.0.0"
              value={newVersion}
              onChange={(e: React.ChangeEvent<HTMLInputElement>) => setNewVersion(e.target.value)}
            />
          </label>
          <button
            type="submit"
            className="btn btn-primary"
            disabled={creating || !newRepo || !newVersion.trim()}
          >
            {creating ? "Creating…" : "Create candidate"}
          </button>
        </form>
        {createErr && <div className="err" style={{ marginTop: 10, fontSize: 12.5 }}>{createErr}</div>}
        {repos.length === 0 && (
          <div className="dim" style={{ marginTop: 10, fontSize: 12.5 }}>
            No repositories available in this workspace. <Link href="/portfolio">Open the portfolio</Link> to add one.
          </div>
        )}
      </section>

      {/* Candidate list */}
      {candidates.length === 0 ? (
        <Empty
          title="No release candidates yet"
          hint="Create a candidate above to open its release checklist. Approval is gated on that checklist — not on a green build."
        />
      ) : (
        <div className="grid g2" style={{ gap: 16 }}>
          {candidates.map((rc: any) => {
            const total: number = rc.checklist_total || 0;
            const done: number = rc.checklist_done || 0;
            const pct = total > 0 ? Math.round((done / total) * 100) : 0;
            const targets: string[] = Array.isArray(rc.targets) ? rc.targets : [];
            return (
              <button
                key={rc.id}
                type="button"
                className="card card-hover"
                onClick={() => openDetail(rc.id)}
                style={{ display: "block", textAlign: "left", width: "100%", cursor: "pointer" }}
              >
                <div className="between" style={{ alignItems: "flex-start", gap: 10 }}>
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontSize: 15.5, fontWeight: 620, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {rc.name}
                    </div>
                    <div className="row wrap" style={{ gap: 6, marginTop: 8 }}>
                      <Pill tone="pill-cobalt">v{rc.version}</Pill>
                      {rc.status && <Pill tone={statusTone(rc.status)}>{String(rc.status).replace(/_/g, " ")}</Pill>}
                      <Pill tone={rc.approved ? "pill-emerald" : "pill-muted"}>
                        {rc.approved ? "approved" : "not approved"}
                      </Pill>
                    </div>
                  </div>
                  <div style={{ textAlign: "right", flexShrink: 0 }}>
                    <div className="mono" style={{ fontSize: 18, fontWeight: 700 }}>{done}/{total}</div>
                    <div className="dim" style={{ fontSize: 9, letterSpacing: "0.08em" }}>CHECKLIST</div>
                  </div>
                </div>

                {targets.length > 0 && (
                  <div className="row wrap" style={{ gap: 6, marginTop: 10 }}>
                    {targets.map((t: string, i: number) => (
                      <Pill key={i} tone="pill-muted">{t}</Pill>
                    ))}
                  </div>
                )}

                <div style={{ marginTop: 12 }}>
                  <ScoreBar value={pct} />
                  <div className="row between" style={{ marginTop: 6, fontSize: 12 }}>
                    <span className="dim">{pct}% of checklist cleared</span>
                    {rc.github_release_status && (
                      <span className="mono dim">GitHub: {rc.github_release_status}</span>
                    )}
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      )}

      {/* Detail drawer */}
      {selectedId !== null && (
        <Drawer onClose={closeDetail} title={detail?.name || "Release candidate"}>
          {detailLoading ? (
            <Loading label="Loading candidate…" />
          ) : !detail ? (
            <Empty title="Could not load this candidate" hint="It may have been removed. Close and refresh." />
          ) : (
            <ReleaseDetail
              detail={detail}
              busyIndex={chkBusy}
              approving={approving}
              error={drawerErr}
              onToggle={(i: number, done: boolean) => toggleChecklist(selectedId, i, done)}
              onApprove={() => approve(selectedId)}
            />
          )}
        </Drawer>
      )}
    </div>
  );
}

function Section({ title, children, tone }: { title: string; children: React.ReactNode; tone?: string }) {
  return (
    <section style={{ marginTop: 18 }}>
      <div className="eyebrow" style={{ color: tone }}>{title}</div>
      <div style={{ marginTop: 8 }}>{children}</div>
    </section>
  );
}

function ReleaseDetail({
  detail,
  busyIndex,
  approving,
  error,
  onToggle,
  onApprove,
}: {
  detail: any;
  busyIndex: number | null;
  approving: boolean;
  error: string;
  onToggle: (i: number, done: boolean) => void;
  onApprove: () => void;
}) {
  const targets: string[] = Array.isArray(detail.targets) ? detail.targets : [];
  const checklist: any[] = Array.isArray(detail.checklist) ? detail.checklist : [];
  const changelog = asList(detail.changelog);
  const limitations = asList(detail.known_limitations);
  const security = asList(detail.security_notes);
  const total = checklist.length;
  const cleared = checklist.filter((c: any) => c.done).length;
  const install: string = detail.install_instructions == null ? "" : String(detail.install_instructions);

  return (
    <div>
      <div className="row wrap" style={{ gap: 8 }}>
        <Pill tone="pill-cobalt">v{detail.version}</Pill>
        {detail.status && <Pill tone={statusTone(detail.status)}>{String(detail.status).replace(/_/g, " ")}</Pill>}
        <Pill tone={detail.approved ? "pill-emerald" : "pill-muted"}>
          {detail.approved ? "approved" : "not approved"}
        </Pill>
        {detail.license && <Pill tone="pill-muted">{detail.license}</Pill>}
      </div>

      {targets.length > 0 && (
        <div className="row wrap" style={{ gap: 6, marginTop: 10 }}>
          {targets.map((t: string, i: number) => (
            <Pill key={i} tone="pill-muted">{t}</Pill>
          ))}
        </div>
      )}

      {/* Checklist — the gate */}
      <Section title={`Release checklist · ${cleared}/${total} cleared`}>
        {checklist.length === 0 ? (
          <p className="dim" style={{ fontSize: 13 }}>This candidate has no checklist items.</p>
        ) : (
          <div>
            {checklist.map((c: any, i: number) => (
              <label
                key={i}
                className="list-row"
                style={{ gap: 10, cursor: busyIndex === i ? "wait" : "pointer", alignItems: "flex-start" }}
              >
                <input
                  type="checkbox"
                  checked={!!c.done}
                  disabled={busyIndex !== null}
                  onChange={() => onToggle(i, !!c.done)}
                  style={{ marginTop: 2 }}
                />
                <span style={{ flex: 1, fontSize: 13.5, color: c.done ? "var(--text-2)" : "var(--text-0)" }}>
                  {c.item}
                </span>
                {c.done && <Pill tone="pill-emerald">done</Pill>}
              </label>
            ))}
          </div>
        )}
      </Section>

      {changelog.length > 0 && (
        <Section title="Changelog">
          <ul className="muted" style={{ margin: 0, paddingLeft: 18, fontSize: 13.5, display: "grid", gap: 4 }}>
            {changelog.map((line: string, i: number) => (
              <li key={i}>{line}</li>
            ))}
          </ul>
        </Section>
      )}

      {install.trim() !== "" && (
        <Section title="Install instructions">
          <pre
            className="mono"
            style={{
              margin: 0,
              padding: 12,
              fontSize: 12.5,
              background: "var(--bg-3)",
              borderRadius: 8,
              whiteSpace: "pre-wrap",
              overflowX: "auto",
            }}
          >
            {install}
          </pre>
        </Section>
      )}

      {limitations.length > 0 && (
        <Section title="Known limitations" tone="var(--amber)">
          <ul className="muted" style={{ margin: 0, paddingLeft: 18, fontSize: 13.5, display: "grid", gap: 4 }}>
            {limitations.map((line: string, i: number) => (
              <li key={i}>{line}</li>
            ))}
          </ul>
        </Section>
      )}

      {security.length > 0 && (
        <Section title="Security notes" tone="var(--red)">
          <ul className="muted" style={{ margin: 0, paddingLeft: 18, fontSize: 13.5, display: "grid", gap: 4 }}>
            {security.map((line: string, i: number) => (
              <li key={i}>{line}</li>
            ))}
          </ul>
        </Section>
      )}

      <div className="hr" style={{ margin: "18px 0" }} />

      <p className="dim" style={{ fontSize: 12.5, marginBottom: 12 }}>
        A release is not complete just because a build succeeded. Approval requires every checklist item cleared.
      </p>

      {error && <div className="err" style={{ marginBottom: 12, fontSize: 12.5 }}>{error}</div>}

      <button
        className="btn btn-primary"
        disabled={approving || !!detail.approved}
        onClick={onApprove}
      >
        {detail.approved ? "Approved" : approving ? "Approving…" : "Approve release"}
      </button>
    </div>
  );
}
