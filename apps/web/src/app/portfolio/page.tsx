"use client";
import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useApp } from "@/components/AppProvider";
import { api, ApiError } from "@/lib/api";
import type { RepoSummary } from "@/lib/types";
import { scoreColor } from "@/lib/types";
import { Empty, Loading, Pill, ScoreBar, StageBadge, StatusBadge } from "@/components/ui";
import { Icon } from "@/components/icons";

const DISPOSITIONS: { value: string; label: string }[] = [
  { value: "finish_now", label: "Finish now" },
  { value: "continue_later", label: "Continue later" },
  { value: "merge_into", label: "Merge into" },
  { value: "extract_shared", label: "Extract shared" },
  { value: "preserve_reference", label: "Preserve reference" },
  { value: "archive", label: "Archive" },
];

function dispLabel(v?: string | null): string {
  if (!v) return "";
  return DISPOSITIONS.find((d: { value: string; label: string }) => d.value === v)?.label || v.replace(/_/g, " ");
}

function uniq(vals: (string | null | undefined)[]): string[] {
  return Array.from(new Set(vals.filter((v: string | null | undefined): v is string => !!v))).sort();
}

function fmtDate(s?: string | null): string {
  if (!s) return "—";
  const d = new Date(s);
  return isNaN(d.getTime()) ? "—" : d.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

export default function PortfolioPage() {
  const { demo } = useApp();
  const [repos, setRepos] = useState<RepoSummary[] | null>(null);
  const [recs, setRecs] = useState<any>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [errs, setErrs] = useState<Record<number, string>>({});

  // filters (client-side, except has_security which is server-filtered)
  const [q, setQ] = useState("");
  const [stage, setStage] = useState("");
  const [buildStatus, setBuildStatus] = useState("");
  const [language, setLanguage] = useState("");
  const [platform, setPlatform] = useState("");
  const [visibility, setVisibility] = useState("");
  const [minReadiness, setMinReadiness] = useState("");
  const [duplicatesOnly, setDuplicatesOnly] = useState(false);
  const [hasSecurity, setHasSecurity] = useState(false);

  const load = useCallback(async () => {
    const qs = new URLSearchParams({ demo: String(demo) });
    if (hasSecurity) qs.set("has_security", "true");
    try {
      const [list, rec] = await Promise.all([
        api.get<any[]>(`/portfolio/repos?${qs.toString()}`),
        api.get<any>(`/recommendations?demo=${demo}`),
      ]);
      setRepos(list as RepoSummary[]);
      setRecs(rec);
    } catch {
      setRepos([]);
      setRecs(null);
    }
  }, [demo, hasSecurity]);

  useEffect(() => {
    setRepos(null);
    load();
  }, [load]);

  async function applyDisposition(id: number, disposition: string) {
    if (!disposition) return;
    setBusyId(id);
    setErrs((p: Record<number, string>) => ({ ...p, [id]: "" }));
    try {
      await api.post(`/portfolio/repos/${id}/disposition`, { disposition, lock: false });
      await load();
    } catch (e) {
      if (e instanceof ApiError) {
        const msg = e.status === 423 ? "Unlock the vault in Settings" : e.message;
        setErrs((p: Record<number, string>) => ({ ...p, [id]: msg }));
      } else {
        setErrs((p: Record<number, string>) => ({ ...p, [id]: "Could not update disposition" }));
      }
    } finally {
      setBusyId(null);
    }
  }

  const stageOpts = useMemo(() => uniq((repos || []).map((r: RepoSummary) => r.stage)), [repos]);
  const buildOpts = useMemo(() => uniq((repos || []).map((r: RepoSummary) => r.build_status)), [repos]);
  const langOpts = useMemo(() => uniq((repos || []).map((r: RepoSummary) => r.primary_language)), [repos]);
  const platformOpts = useMemo(
    () => uniq((repos || []).flatMap((r: RepoSummary) => r.platforms || [])),
    [repos],
  );
  const visOpts = useMemo(() => uniq((repos || []).map((r: RepoSummary) => r.visibility)), [repos]);

  const filtered = useMemo(() => {
    const list = repos || [];
    const needle = q.trim().toLowerCase();
    const minR = minReadiness ? Number(minReadiness) : null;
    return list.filter((r: RepoSummary) => {
      if (needle && !(`${r.name} ${r.full_name || ""}`.toLowerCase().includes(needle))) return false;
      if (stage && r.stage !== stage) return false;
      if (buildStatus && r.build_status !== buildStatus) return false;
      if (language && (r.primary_language || "").toLowerCase() !== language.toLowerCase()) return false;
      if (platform && !(r.platforms || []).includes(platform)) return false;
      if (visibility && r.visibility !== visibility) return false;
      if (minR != null && (r.ship_score || 0) < minR) return false;
      if (duplicatesOnly && !r.family_id) return false;
      return true;
    });
  }, [repos, q, stage, buildStatus, language, platform, visibility, minReadiness, duplicatesOnly]);

  if (repos === null) return <Loading label="Loading portfolio…" />;

  if (repos.length === 0) {
    return (
      <Empty
        title="No repositories in this workspace"
        hint={
          demo
            ? "The demonstration workspace has no repositories yet."
            : "Connect a source and run a scan from the Sources tab, or switch to Demo to explore with sample data."
        }
      />
    );
  }

  const total = repos.length;
  const familyCount = new Set(
    repos.map((r: RepoSummary) => r.family_id).filter((f: number | null | undefined): f is number => !!f),
  ).size;
  const runnable = repos.filter((r: RepoSummary) => r.build_status === "passing").length;

  const ranked: any[] = recs?.recommendations || [];
  const cats: any = recs?.categories || {};
  const top: any = ranked[0];
  const rest: any[] = ranked.slice(1, 5);

  return (
    <div className="grid" style={{ gap: 20 }}>
      {/* Header */}
      <div className="between wrap" style={{ gap: 12, alignItems: "flex-end" }}>
        <div>
          <div className="eyebrow row" style={{ gap: 8, color: "var(--cobalt)" }}>
            <Icon name="portfolio" size={16} /> Inventory
          </div>
          <h1 className="h-hero" style={{ marginTop: 6 }}>Portfolio</h1>
        </div>
        <div className="row wrap mono" style={{ gap: 8, color: "var(--text-3)", fontSize: 13 }}>
          <span>{total} {total === 1 ? "repository" : "repositories"}</span>
          <span>·</span>
          <span>{familyCount} {familyCount === 1 ? "family" : "families"}</span>
          <span>·</span>
          <span style={{ color: "var(--emerald)" }}>{runnable} runnable</span>
        </div>
      </div>

      {/* Recommendation ranking */}
      {ranked.length > 0 && (
        <section className="card" style={{ padding: 20 }}>
          <div className="eyebrow" style={{ color: "var(--cobalt)" }}>Recommendation ranking · finish next</div>

          {top && (
            <div className="card solid" style={{ marginTop: 12, borderColor: "var(--cobalt)" }}>
              <div className="between wrap" style={{ gap: 10, alignItems: "flex-start" }}>
                <div style={{ minWidth: 0, flex: 1 }}>
                  <div className="row wrap" style={{ gap: 8, alignItems: "center" }}>
                    <Pill tone="pill-cobalt">Best to finish next</Pill>
                    <span style={{ fontSize: 16, fontWeight: 640 }}>{top.name}</span>
                  </div>
                  {top.why && (
                    <p className="muted" style={{ marginTop: 8, fontSize: 13.5, maxWidth: 680 }}>{top.why}</p>
                  )}
                  <div className="row wrap" style={{ gap: 8, marginTop: 10 }}>
                    {top.estimated_work && <span className="pill pill-muted">≈ {top.estimated_work}</span>}
                    {top.largest_blocker && <span className="pill pill-amber">blocker: {top.largest_blocker}</span>}
                  </div>
                </div>
                <div style={{ textAlign: "right", flexShrink: 0 }}>
                  <div className="mono" style={{ fontSize: 30, fontWeight: 700, color: scoreColor(top.score) }}>
                    {Math.round(top.score)}
                  </div>
                  <div className="dim" style={{ fontSize: 10, letterSpacing: "0.08em" }}>FINISH SCORE</div>
                </div>
              </div>
              {top.repository_id != null && (
                <div className="row" style={{ marginTop: 12 }}>
                  <Link href={`/portfolio/${top.repository_id}`} className="btn btn-primary btn-sm">Open dossier →</Link>
                </div>
              )}
            </div>
          )}

          {rest.length > 0 && (
            <table className="tbl" style={{ marginTop: 14 }}>
              <thead>
                <tr>
                  <th style={{ width: 40 }}>#</th>
                  <th>Project</th>
                  <th style={{ width: 64 }}>Score</th>
                  <th>Est. work</th>
                  <th>Largest blocker</th>
                  <th>Why not higher</th>
                </tr>
              </thead>
              <tbody>
                {rest.map((r: any) => (
                  <tr key={r.rank}>
                    <td className="mono dim">{r.rank}</td>
                    <td>
                      {r.repository_id != null ? (
                        <Link href={`/portfolio/${r.repository_id}`}>{r.name}</Link>
                      ) : (
                        r.name
                      )}
                    </td>
                    <td className="mono" style={{ color: scoreColor(r.score) }}>{Math.round(r.score)}</td>
                    <td className="muted" style={{ fontSize: 12.5 }}>{r.estimated_work || "—"}</td>
                    <td className="muted" style={{ fontSize: 12.5 }}>{r.largest_blocker || "—"}</td>
                    <td className="dim" style={{ fontSize: 12 }}>{r.why_not_higher || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          {(cats.most_complete || cats.most_ambitious) && (
            <div className="row wrap" style={{ gap: 20, marginTop: 14 }} >
              {cats.most_complete && (
                <div>
                  <div className="eyebrow" style={{ color: "var(--emerald)" }}>Most complete</div>
                  <div style={{ marginTop: 4, fontSize: 13.5 }}>
                    {cats.most_complete.repository_id != null ? (
                      <Link href={`/portfolio/${cats.most_complete.repository_id}`}>{cats.most_complete.name}</Link>
                    ) : (
                      cats.most_complete.name
                    )}
                    {cats.most_complete.ship_score != null && (
                      <span className="mono dim" style={{ marginLeft: 8 }}>
                        {Math.round(cats.most_complete.ship_score)}
                      </span>
                    )}
                  </div>
                </div>
              )}
              {cats.most_ambitious && (
                <div>
                  <div className="eyebrow" style={{ color: "var(--amber)" }}>Most ambitious</div>
                  <div style={{ marginTop: 4, fontSize: 13.5 }}>
                    {cats.most_ambitious.repository_id != null ? (
                      <Link href={`/portfolio/${cats.most_ambitious.repository_id}`}>{cats.most_ambitious.name}</Link>
                    ) : (
                      cats.most_ambitious.name
                    )}
                    {cats.most_ambitious.ship_score != null && (
                      <span className="mono dim" style={{ marginLeft: 8 }}>
                        {Math.round(cats.most_ambitious.ship_score)}
                      </span>
                    )}
                  </div>
                </div>
              )}
            </div>
          )}
        </section>
      )}

      {/* Filter bar */}
      <section className="card">
        <div className="eyebrow">Filters</div>
        <div className="grid g4" style={{ gap: 12, marginTop: 12 }}>
          <label className="field">
            <span className="lab">Search</span>
            <input
              className="input"
              placeholder="name…"
              value={q}
              onChange={(e: React.ChangeEvent<HTMLInputElement>) => setQ(e.target.value)}
            />
          </label>
          <label className="field">
            <span className="lab">Stage</span>
            <select className="select" value={stage} onChange={(e: React.ChangeEvent<HTMLSelectElement>) => setStage(e.target.value)}>
              <option value="">All</option>
              {stageOpts.map((s: string) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </label>
          <label className="field">
            <span className="lab">Build</span>
            <select className="select" value={buildStatus} onChange={(e: React.ChangeEvent<HTMLSelectElement>) => setBuildStatus(e.target.value)}>
              <option value="">All</option>
              {buildOpts.map((s: string) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </label>
          <label className="field">
            <span className="lab">Language</span>
            <select className="select" value={language} onChange={(e: React.ChangeEvent<HTMLSelectElement>) => setLanguage(e.target.value)}>
              <option value="">All</option>
              {langOpts.map((s: string) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </label>
          <label className="field">
            <span className="lab">Platform</span>
            <select className="select" value={platform} onChange={(e: React.ChangeEvent<HTMLSelectElement>) => setPlatform(e.target.value)}>
              <option value="">All</option>
              {platformOpts.map((s: string) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </label>
          <label className="field">
            <span className="lab">Visibility</span>
            <select className="select" value={visibility} onChange={(e: React.ChangeEvent<HTMLSelectElement>) => setVisibility(e.target.value)}>
              <option value="">All</option>
              {visOpts.map((s: string) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </label>
          <label className="field">
            <span className="lab">Min readiness</span>
            <input
              className="input"
              type="number"
              min={0}
              max={100}
              placeholder="0"
              value={minReadiness}
              onChange={(e: React.ChangeEvent<HTMLInputElement>) => setMinReadiness(e.target.value)}
            />
          </label>
          <div className="field" style={{ justifyContent: "flex-end" }}>
            <span className="lab">Toggles</span>
            <div className="row wrap" style={{ gap: 14, minHeight: 38, alignItems: "center" }}>
              <label className="row" style={{ gap: 6, cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={duplicatesOnly}
                  onChange={(e: React.ChangeEvent<HTMLInputElement>) => setDuplicatesOnly(e.target.checked)}
                />
                <span style={{ fontSize: 13 }}>Duplicates</span>
              </label>
              <label className="row" style={{ gap: 6, cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={hasSecurity}
                  onChange={(e: React.ChangeEvent<HTMLInputElement>) => setHasSecurity(e.target.checked)}
                />
                <span style={{ fontSize: 13 }}>Security concerns</span>
              </label>
            </div>
          </div>
        </div>
        <div className="row between" style={{ marginTop: 12 }}>
          <span className="dim" style={{ fontSize: 12.5 }}>
            Showing {filtered.length} of {total}
          </span>
          <button
            className="btn btn-ghost btn-sm"
            onClick={() => {
              setQ("");
              setStage("");
              setBuildStatus("");
              setLanguage("");
              setPlatform("");
              setVisibility("");
              setMinReadiness("");
              setDuplicatesOnly(false);
              setHasSecurity(false);
            }}
          >
            Reset
          </button>
        </div>
      </section>

      {/* Repo grid */}
      {filtered.length === 0 ? (
        <Empty title="No repositories match these filters" hint="Adjust or reset the filters above." />
      ) : (
        <div className="grid g3" style={{ gap: 16 }}>
          {filtered.map((r: RepoSummary) => (
            <Link key={r.id} href={`/portfolio/${r.id}`} className="card card-hover" style={{ display: "block" }}>
              <div className="between" style={{ alignItems: "flex-start", gap: 10 }}>
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontSize: 15.5, fontWeight: 620, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {r.name}
                  </div>
                  <div className="row wrap" style={{ gap: 6, marginTop: 8 }}>
                    {r.family_id != null && <Pill tone="pill-cobalt">family</Pill>}
                    <StageBadge stage={r.stage} />
                    <StatusBadge label="build" status={r.build_status} />
                    {r.build_status === "failing" && <Pill tone="pill-red">review</Pill>}
                  </div>
                </div>
                <div style={{ textAlign: "right", flexShrink: 0 }}>
                  <div className="mono" style={{ fontSize: 20, fontWeight: 700, color: scoreColor(r.ship_score) }}>
                    {r.ship_score == null ? "—" : Math.round(r.ship_score)}
                  </div>
                  <div className="dim" style={{ fontSize: 9, letterSpacing: "0.08em" }}>SHIP</div>
                </div>
              </div>

              <div style={{ marginTop: 10 }}>
                <ScoreBar value={r.ship_score ?? 0} />
              </div>

              <div className="row wrap dim" style={{ gap: 10, marginTop: 10, fontSize: 12.5 }}>
                {r.primary_language && <span>{r.primary_language}</span>}
                {r.frameworks && r.frameworks.length > 0 && <span>{r.frameworks[0]}</span>}
                <span>{r.visibility}</span>
              </div>

              <div className="row between" style={{ marginTop: 8, fontSize: 12 }}>
                <span className="dim">{fmtDate(r.last_commit_at)}</span>
                <span className="mono dim">{(r.loc || 0).toLocaleString()} LOC</span>
              </div>

              {r.disposition && (
                <div style={{ marginTop: 8 }}>
                  <Pill tone="pill-muted">{dispLabel(r.disposition)}</Pill>
                </div>
              )}

              {/* Disposition control — stop propagation so it doesn't navigate */}
              <div
                className="hr"
                style={{ margin: "12px 0 10px" }}
                onClick={(e: React.MouseEvent) => e.stopPropagation()}
              />
              <div
                onClick={(e: React.MouseEvent) => {
                  e.preventDefault();
                  e.stopPropagation();
                }}
              >
                <label className="field">
                  <span className="lab">Disposition</span>
                  <select
                    className="select"
                    disabled={busyId === r.id}
                    value={r.disposition || ""}
                    onChange={(e: React.ChangeEvent<HTMLSelectElement>) => applyDisposition(r.id, e.target.value)}
                  >
                    <option value="">Set disposition…</option>
                    {DISPOSITIONS.map((d: { value: string; label: string }) => (
                      <option key={d.value} value={d.value}>{d.label}</option>
                    ))}
                  </select>
                </label>
                {errs[r.id] && (
                  <div className="err" style={{ marginTop: 6, fontSize: 12 }}>{errs[r.id]}</div>
                )}
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
