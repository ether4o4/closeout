"use client";
import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useApp } from "@/components/AppProvider";
import { api, ApiError } from "@/lib/api";
import { scoreColor } from "@/lib/types";
import { Pill, StageBadge, ScoreBar, TruthPill, Loading, Empty } from "@/components/ui";
import { Icon } from "@/components/icons";

const SIGNAL_KEYS = ["name", "deps", "structure", "readme", "files"] as const;

function confidenceTone(confidence?: string): string {
  const c = (confidence || "").toLowerCase();
  if (c === "high") return "pill-emerald";
  if (c === "medium") return "pill-cobalt";
  if (c === "low") return "pill-amber";
  return "pill-muted";
}

function roleTone(role?: string): string {
  return (role || "").toLowerCase() === "canonical" ? "pill-emerald" : "pill-cobalt";
}

function fmtDate(value?: string | null): string {
  if (!value) return "—";
  const d = new Date(value);
  if (isNaN(d.getTime())) return String(value);
  return d.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

function decisionText(d: any): string {
  if (d == null) return "";
  if (typeof d === "string") return d;
  return d.statement || d.title || d.detail || JSON.stringify(d);
}

export default function Page({ params }: { params: { id: string } }) {
  const id = params.id;
  const { demo, vaultUnlocked } = useApp();

  const [family, setFamily] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setNotFound(false);
    try {
      const f = await api.get<any>(`/families/${id}?demo=${demo}`);
      setFamily(f);
    } catch (e: any) {
      setFamily(null);
      setNotFound(true);
    } finally {
      setLoading(false);
    }
  }, [id, demo]);

  useEffect(() => {
    load();
  }, [load]);

  async function mutate(key: string, path: string) {
    setBusy(key);
    setNote(null);
    try {
      await api.post(path);
      await load();
    } catch (err: any) {
      if (err instanceof ApiError && err.status === 423) setNote("Unlock the vault in Settings.");
      else setNote(err?.error || err?.message || "Action failed.");
    } finally {
      setBusy(null);
    }
  }

  function setCanonical(rid: number | string) {
    mutate(`canonical-${rid}`, `/families/${id}/canonical?repository_id=${rid}`);
  }

  function toggleConfirm(rid: number | string, confirmed: boolean) {
    mutate(`confirm-${rid}`, `/families/${id}/members/${rid}/confirm?confirmed=${confirmed}`);
  }

  if (loading) return <Loading label="Loading family…" />;
  if (notFound || !family)
    return (
      <Empty
        title="Family not found"
        hint="This family may have been removed, or it belongs to the other workspace scope."
      />
    );

  const members: any[] = Array.isArray(family.members) ? family.members : [];
  const timeline: any[] = Array.isArray(family.timeline) ? family.timeline : [];
  const matrix: any = family.feature_matrix || null;
  const matrixRepos: any[] = matrix && Array.isArray(matrix.repos) ? matrix.repos : [];
  const matrixRows: any[] = matrix && Array.isArray(matrix.rows) ? matrix.rows : [];
  const reusable: string[] = Array.isArray(family.reusable_components) ? family.reusable_components : [];
  const conflicts: any[] = Array.isArray(family.conflicting_decisions) ? family.conflicting_decisions : [];

  return (
    <div className="grid" style={{ gap: 20 }}>
      {/* HEADER */}
      <section className="card" style={{ padding: 24, borderColor: "var(--sep-strong)" }}>
        <div className="between wrap" style={{ alignItems: "flex-start", gap: 20 }}>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div className="eyebrow" style={{ color: "var(--cobalt)" }}>
              <span className="row" style={{ gap: 6 }}>
                <Icon name="families" size={13} /> Project family
              </span>
            </div>
            <h1 className="h-hero" style={{ marginTop: 8 }}>
              {family.canonical_name || "Unnamed family"}
            </h1>
            {family.purpose && (
              <p className="muted" style={{ marginTop: 12, maxWidth: 680, fontSize: 14.5, lineHeight: 1.6 }}>
                {family.purpose}
              </p>
            )}
            <div className="row wrap" style={{ gap: 8, marginTop: 14 }}>
              {family.confidence && (
                <Pill tone={confidenceTone(family.confidence)}>{family.confidence} confidence</Pill>
              )}
              <Pill tone="pill-cobalt">
                {members.length} member{members.length === 1 ? "" : "s"}
              </Pill>
            </div>
          </div>
          {family.merge_strategy && (
            <div className="card solid" style={{ padding: 16, minWidth: 200 }}>
              <div className="eyebrow" style={{ marginBottom: 8 }}>
                Merge strategy
              </div>
              <div style={{ fontSize: 14.5, fontWeight: 600, lineHeight: 1.5 }}>{family.merge_strategy}</div>
            </div>
          )}
        </div>
        {!vaultUnlocked && (
          <p className="dim" style={{ marginTop: 14, fontSize: 12.5 }}>
            <Icon name="lock" size={13} /> Vault is locked — some actions may require unlocking it in Settings.
          </p>
        )}
        {note && (
          <p className="mono" style={{ marginTop: 12, fontSize: 12.5, color: "var(--amber)" }}>
            {note}
          </p>
        )}
      </section>

      {/* MEMBERS */}
      <section className="grid" style={{ gap: 12 }}>
        <div className="section-title">Members &amp; inferred relationships</div>
        {members.length === 0 ? (
          <Empty title="No members recorded" hint="Run a scan to populate this family with repositories." />
        ) : (
          members.map((m: any, i: number) => {
            const rid = m.repository_id;
            const signals: any = m.signals || {};
            const evidence: string[] = Array.isArray(m.evidence) ? m.evidence : [];
            const confirmKey = `confirm-${rid}`;
            const canonKey = `canonical-${rid}`;
            const isCanonical = (m.role || "").toLowerCase() === "canonical";
            return (
              <div key={m.repository_id ?? i} className="card">
                <div className="between wrap" style={{ alignItems: "flex-start", gap: 12 }}>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div className="row wrap" style={{ gap: 8, alignItems: "center" }}>
                      <Link
                        href={`/portfolio/${rid}`}
                        style={{ fontSize: 16, fontWeight: 600, letterSpacing: "-0.01em", color: "inherit" }}
                      >
                        {m.name || `Repository #${rid}`}
                      </Link>
                      {m.role && <Pill tone={roleTone(m.role)}>{m.role}</Pill>}
                      {m.relationship_type && (
                        <Pill tone="pill-muted">{String(m.relationship_type).replace(/_/g, " ")}</Pill>
                      )}
                      {m.stage && <StageBadge stage={m.stage} />}
                      {m.user_confirmed && <Pill tone="pill-emerald">confirmed</Pill>}
                      {m.superseded_by_id != null && <Pill tone="pill-red">superseded</Pill>}
                    </div>
                    <div className="row wrap" style={{ gap: 14, marginTop: 10, alignItems: "center" }}>
                      {typeof m.similarity === "number" && (
                        <span className="mono dim" style={{ fontSize: 12 }}>
                          similarity {Math.round(m.similarity * 100)}%
                        </span>
                      )}
                      {m.ship_score != null && (
                        <span className="row" style={{ gap: 8, alignItems: "center" }}>
                          <span className="eyebrow">Ship</span>
                          <div style={{ width: 90 }}>
                            <ScoreBar value={Number(m.ship_score)} />
                          </div>
                          <span
                            className="mono"
                            style={{ fontSize: 13, fontWeight: 700, color: scoreColor(m.ship_score) }}
                          >
                            {Math.round(Number(m.ship_score))}
                          </span>
                        </span>
                      )}
                    </div>
                  </div>
                  <div className="row wrap" style={{ gap: 8 }}>
                    <button
                      className="btn btn-ghost btn-sm"
                      onClick={() => setCanonical(rid)}
                      disabled={busy === canonKey || isCanonical}
                      title={isCanonical ? "Already canonical" : "Make this the canonical member"}
                    >
                      {busy === canonKey ? <span className="spinner" /> : null} Set canonical
                    </button>
                    <button
                      className={`btn btn-sm ${m.user_confirmed ? "btn-primary" : "btn-ghost"}`}
                      onClick={() => toggleConfirm(rid, !m.user_confirmed)}
                      disabled={busy === confirmKey}
                    >
                      {busy === confirmKey ? <span className="spinner" /> : null}{" "}
                      {m.user_confirmed ? "Confirmed" : "Confirm relationship"}
                    </button>
                  </div>
                </div>

                {/* SIGNALS */}
                <div className="grid g3" style={{ gap: 10, marginTop: 16 }}>
                  {SIGNAL_KEYS.map((k: string) => {
                    const raw = signals[k];
                    const val = typeof raw === "number" ? Math.round(raw * 100) : 0;
                    return (
                      <div key={k}>
                        <div className="between" style={{ marginBottom: 4 }}>
                          <span className="eyebrow">{k}</span>
                          <span className="mono dim" style={{ fontSize: 11 }}>
                            {typeof raw === "number" ? `${val}%` : "—"}
                          </span>
                        </div>
                        <ScoreBar value={val} />
                      </div>
                    );
                  })}
                </div>

                {/* EVIDENCE */}
                <div style={{ marginTop: 16 }}>
                  <div className="eyebrow" style={{ marginBottom: 8 }}>
                    Evidence for this relationship
                  </div>
                  {evidence.length ? (
                    <div className="grid" style={{ gap: 6 }}>
                      {evidence.map((ev: string, j: number) => (
                        <div key={j} className="row" style={{ gap: 8, alignItems: "flex-start" }}>
                          <span
                            style={{
                              width: 6,
                              height: 6,
                              borderRadius: "50%",
                              marginTop: 7,
                              flexShrink: 0,
                              background: "var(--cobalt)",
                            }}
                          />
                          <span className="muted" style={{ fontSize: 13, lineHeight: 1.5 }}>
                            {ev}
                          </span>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="dim" style={{ fontSize: 12.5, margin: 0 }}>
                      No evidence recorded for this inferred relationship.
                    </p>
                  )}
                </div>
              </div>
            );
          })
        )}
      </section>

      {/* TIMELINE */}
      {timeline.length > 0 && (
        <section className="card">
          <div className="section-title">How the idea evolved</div>
          <div className="grid" style={{ gap: 0, marginTop: 4 }}>
            {timeline.map((t: any, i: number) => (
              <div key={i} className="list-row" style={{ alignItems: "center", gap: 12 }}>
                <span className="mono dim" style={{ fontSize: 11, width: 22, flexShrink: 0 }}>
                  {i + 1}.
                </span>
                <span
                  style={{
                    width: 10,
                    height: 10,
                    borderRadius: "50%",
                    flexShrink: 0,
                    background: scoreColor(t.ship_score),
                  }}
                />
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontSize: 14, fontWeight: 560 }}>{t.name || "Unnamed"}</div>
                  <div className="dim" style={{ fontSize: 12 }}>
                    last commit {fmtDate(t.last_commit_at)}
                  </div>
                </div>
                {t.ship_score != null && (
                  <span
                    className="mono"
                    style={{ fontSize: 13, fontWeight: 700, color: scoreColor(t.ship_score) }}
                  >
                    {Math.round(Number(t.ship_score))}
                  </span>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      {/* FEATURE COMPARISON MATRIX */}
      {matrixRows.length > 0 && matrixRepos.length > 0 && (
        <section className="card">
          <div className="section-title">Feature comparison matrix</div>
          <p className="dim" style={{ fontSize: 12.5, marginTop: -4, marginBottom: 12 }}>
            The strongest implementation of each feature is marked with{" "}
            <span style={{ color: "var(--emerald)" }}>★</span>.
          </p>
          <div style={{ overflowX: "auto" }}>
            <table className="tbl">
              <thead>
                <tr>
                  <th>Feature</th>
                  {matrixRepos.map((r: any) => (
                    <th key={r.id}>{r.name}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {matrixRows.map((row: any, i: number) => {
                  const byRepo: any = row.by_repo || {};
                  return (
                    <tr key={i}>
                      <td style={{ fontWeight: 560 }}>{row.feature}</td>
                      {matrixRepos.map((r: any) => {
                        const truth = byRepo[r.id];
                        const strongest = row.strongest_repo_id != null && r.id === row.strongest_repo_id;
                        return (
                          <td
                            key={r.id}
                            style={
                              strongest
                                ? {
                                    outline: "1px solid var(--emerald)",
                                    outlineOffset: -1,
                                    borderRadius: 6,
                                  }
                                : undefined
                            }
                          >
                            <span className="row" style={{ gap: 6, alignItems: "center" }}>
                              {truth ? (
                                <TruthPill truth={String(truth)} />
                              ) : (
                                <span className="dim">—</span>
                              )}
                              {strongest && (
                                <span
                                  style={{ color: "var(--emerald)", fontSize: 13 }}
                                  title="Strongest implementation"
                                  aria-label="strongest implementation"
                                >
                                  ★
                                </span>
                              )}
                            </span>
                          </td>
                        );
                      })}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* REUSABLE COMPONENTS */}
      {reusable.length > 0 && (
        <section className="card">
          <div className="section-title">Reusable components</div>
          <div className="row wrap" style={{ gap: 6, marginTop: 4 }}>
            {reusable.map((c: string, i: number) => (
              <Pill key={i} tone="pill-muted" className="mono">
                {c}
              </Pill>
            ))}
          </div>
        </section>
      )}

      {/* CONFLICTING DECISIONS */}
      {conflicts.length > 0 && (
        <section className="card">
          <div className="section-title">Conflicting decisions</div>
          <div className="grid" style={{ gap: 10, marginTop: 4 }}>
            {conflicts.map((d: any, i: number) => (
              <div key={i} className="card solid" style={{ borderColor: "var(--amber)" }}>
                <div className="row wrap" style={{ gap: 8, alignItems: "center" }}>
                  <Pill tone="pill-amber">conflict</Pill>
                  {d && typeof d === "object" && d.status && (
                    <Pill tone="pill-muted">{String(d.status).replace(/_/g, " ")}</Pill>
                  )}
                  <span style={{ fontSize: 14, fontWeight: 560 }}>{decisionText(d)}</span>
                </div>
                {d && typeof d === "object" && d.reasoning && (
                  <div className="muted" style={{ fontSize: 13, marginTop: 8 }}>
                    {d.reasoning}
                  </div>
                )}
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
