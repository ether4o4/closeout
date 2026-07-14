"use client";
import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useApp } from "@/components/AppProvider";
import { api, ApiError } from "@/lib/api";
import type { Dossier } from "@/lib/types";
import { scoreColor } from "@/lib/types";
import {
  ClaimPill,
  Drawer,
  Empty,
  Loading,
  Pill,
  ScoreBar,
  ScoreRing,
  SeverityPill,
  StageBadge,
  StatusBadge,
  TruthPill,
} from "@/components/ui";
import { Icon } from "@/components/icons";

type Tab = "reality" | "features" | "claims" | "blockers" | "plan";

const TABS: { key: Tab; label: string }[] = [
  { key: "reality", label: "Current reality" },
  { key: "features", label: "Feature truth" },
  { key: "claims", label: "Claim vs reality" },
  { key: "blockers", label: "Blockers" },
  { key: "plan", label: "Completion plan" },
];

function evidenceLabel(ev: any): string {
  if (ev == null) return "";
  if (typeof ev === "string") return ev;
  return ev.label || ev.path || ev.kind || "evidence";
}

export default function Page({ params }: { params: { id: string } }) {
  const id = params.id;
  const { demo, vaultUnlocked } = useApp();
  const router = useRouter();

  const [detail, setDetail] = useState<any>(null);
  const [dossier, setDossier] = useState<Dossier | null>(null);
  const [scores, setScores] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState<Tab>("reality");
  const [showScoreDrawer, setShowScoreDrawer] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [d, dos, sc] = await Promise.all([
        api.get<any>(`/portfolio/repos/${id}`),
        api.get<Dossier>(`/portfolio/repos/${id}/dossier`),
        api.get<any>(`/portfolio/repos/${id}/scores`),
      ]);
      setDetail(d);
      setDossier(dos);
      setScores(sc);
    } catch {
      setDetail(null);
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  async function runReanalyze() {
    setBusy("reanalyze");
    setNote(null);
    try {
      await api.post(`/portfolio/repos/${id}/reanalyze`);
      await load();
      setNote("Re-analysis complete.");
    } catch (err: any) {
      if (err instanceof ApiError && err.status === 423) setNote("Unlock the vault in Settings.");
      else setNote(err?.message || "Re-analysis failed.");
    } finally {
      setBusy(null);
    }
  }

  async function createReleaseCandidate() {
    setBusy("release");
    setNote(null);
    try {
      await api.post("/releases", { repository_id: Number(id), version: "0.1.0" });
      router.push("/releases");
    } catch (err: any) {
      if (err instanceof ApiError && err.status === 423) setNote("Unlock the vault in Settings.");
      else setNote(err?.message || "Could not create a release candidate.");
      setBusy(null);
    }
  }

  if (loading) return <Loading />;
  if (!detail) return <Empty title="Project not found" hint="This repository may have been removed, or belongs to the other scope." />;

  const repo = detail.repo || {};
  const shipScore = scores?.ship_score ?? repo.ship_score ?? null;
  const intent: any = dossier?.reconstructed_intent || {};
  const dimEntries: [string, any][] = Object.entries(scores?.dimensions || {}).filter(([k]) => k !== "ship_score");

  return (
    <div className="grid" style={{ gap: 20 }}>
      {/* HEADER */}
      <section className="card" style={{ padding: 24, borderColor: "var(--sep-strong)" }}>
        <div className="between" style={{ alignItems: "flex-start", gap: 20 }}>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div className="eyebrow" style={{ color: "var(--cobalt)" }}>Project dossier</div>
            <h1 className="h-hero" style={{ marginTop: 8 }}>{repo.name || dossier?.name || `Repository #${id}`}</h1>
            <div className="row wrap" style={{ gap: 8, marginTop: 12 }}>
              {repo.stage && <StageBadge stage={repo.stage} />}
              {repo.build_status && <StatusBadge label="build" status={repo.build_status} />}
              {repo.test_status && <StatusBadge label="test" status={repo.test_status} />}
              {repo.primary_language && <Pill tone="pill-muted">{repo.primary_language}</Pill>}
              {typeof repo.loc === "number" && <Pill tone="pill-muted">{repo.loc.toLocaleString()} LOC</Pill>}
            </div>
            {detail.description && (
              <p className="muted" style={{ marginTop: 16, maxWidth: 660, fontSize: 14.5 }}>{detail.description}</p>
            )}
          </div>
          <ScoreRing score={shipScore} size={112} />
        </div>

        <div className="row wrap" style={{ marginTop: 20, gap: 10 }}>
          <Link href={`/build?repo=${id}`} className="btn btn-primary">
            <Icon name="build" size={16} /> Build Room
          </Link>
          <Link href={`/forge?repo=${id}`} className="btn btn-ghost">
            <Icon name="forge" size={16} /> Forge prompt
          </Link>
          <button className="btn btn-ghost" onClick={runReanalyze} disabled={busy === "reanalyze"}>
            {busy === "reanalyze" ? <span className="spinner" /> : <Icon name="search" size={16} />} Re-analyze
          </button>
          <button className="btn btn-ghost" onClick={() => setShowScoreDrawer(true)}>
            Why this score?
          </button>
          <button className="btn btn-ghost" onClick={createReleaseCandidate} disabled={busy === "release"}>
            {busy === "release" ? <span className="spinner" /> : <Icon name="releases" size={16} />} Create release candidate
          </button>
        </div>
        {!vaultUnlocked && (
          <p className="dim" style={{ marginTop: 12, fontSize: 12.5 }}>
            <Icon name="lock" size={13} /> Vault is locked — some actions may require unlocking it in Settings.
          </p>
        )}
        {note && (
          <p className="mono" style={{ marginTop: 12, fontSize: 12.5, color: "var(--amber)" }}>{note}</p>
        )}
      </section>

      {/* TABS */}
      <div className="row wrap" style={{ gap: 8 }}>
        {TABS.map((t: { key: Tab; label: string }) => (
          <button
            key={t.key}
            className={`btn btn-sm ${tab === t.key ? "btn-primary" : "btn-ghost"}`}
            onClick={() => setTab(t.key)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* REALITY */}
      {tab === "reality" && (
        <div className="grid" style={{ gap: 20 }}>
          <section className="card">
            <div className="section-title">Current reality</div>
            {dossier?.current_reality?.length ? (
              <div>
                {dossier.current_reality.map((r: { question: string; ok: boolean; note: string }, i: number) => (
                  <div key={i} className="list-row" style={{ alignItems: "flex-start" }}>
                    <span
                      style={{
                        width: 10,
                        height: 10,
                        borderRadius: "50%",
                        marginTop: 5,
                        flexShrink: 0,
                        background: r.ok ? "var(--emerald)" : "var(--red)",
                      }}
                    />
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ fontSize: 14 }}>{r.question}</div>
                      <div className="dim" style={{ fontSize: 12.5 }}>{r.note}</div>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="dim" style={{ fontSize: 13 }}>No reality checks available.</p>
            )}
          </section>

          <section className="card">
            <div className="section-title">Reconstructed intent</div>
            <div className="grid g2" style={{ gap: 14, marginTop: 4 }}>
              <ChipGroup label="Explicit claims" tone="pill-cobalt" items={intent.explicit_claims} />
              <ChipGroup label="Verified in code" tone="pill-emerald" items={intent.verified_in_code} />
              <ChipGroup label="Partially implemented" tone="pill-amber" items={intent.partially_implemented} />
              <ChipGroup label="Planned / docs only" tone="pill-red" items={intent.planned_or_docs_only} />
            </div>
            {intent.ai_inference_note && (
              <p className="dim" style={{ marginTop: 14, fontSize: 12.5 }}>{intent.ai_inference_note}</p>
            )}
          </section>
        </div>
      )}

      {/* FEATURES */}
      {tab === "features" && (
        <section className="card">
          <div className="section-title">Feature truth table</div>
          {dossier?.feature_truth_table?.length ? (
            <div style={{ overflowX: "auto" }}>
              <table className="tbl">
                <thead>
                  <tr>
                    <th>Feature</th>
                    <th>Truth</th>
                    <th>Confidence</th>
                    <th>Rationale</th>
                    <th>Evidence</th>
                  </tr>
                </thead>
                <tbody>
                  {dossier.feature_truth_table.map((f: any, i: number) => (
                    <tr key={i}>
                      <td style={{ fontWeight: 560 }}>{f.feature}</td>
                      <td><TruthPill truth={f.truth} /></td>
                      <td className="mono" style={{ fontSize: 12.5 }}>{f.confidence}</td>
                      <td className="muted" style={{ fontSize: 13, maxWidth: 300 }}>{f.rationale}</td>
                      <td>
                        <div className="row wrap" style={{ gap: 4 }}>
                          {(f.evidence || []).map((ev: any, j: number) => (
                            <Pill key={j} tone={ev?.supports ? "pill-emerald" : "pill-muted"}>{evidenceLabel(ev)}</Pill>
                          ))}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty title="No feature claims detected" hint="Re-analyze this project to build the feature truth table." />
          )}
        </section>
      )}

      {/* CLAIMS */}
      {tab === "claims" && (
        <section className="card">
          <div className="section-title">Claim vs reality</div>
          {dossier?.claim_vs_reality?.length ? (
            <div>
              {dossier.claim_vs_reality.map((c: any, i: number) => (
                <div key={i} className="list-row" style={{ alignItems: "flex-start" }}>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div className="row wrap" style={{ gap: 8, alignItems: "center" }}>
                      <span style={{ fontSize: 14, fontWeight: 560 }}>{c.claim}</span>
                      <ClaimPill status={c.status} />
                    </div>
                    <div className="muted" style={{ fontSize: 13, marginTop: 4 }}>{c.rationale}</div>
                    <div className="row wrap" style={{ gap: 4, marginTop: 6 }}>
                      {(c.evidence || []).map((ev: any, j: number) => (
                        <Pill key={j} tone={ev?.supports ? "pill-emerald" : "pill-muted"}>{evidenceLabel(ev)}</Pill>
                      ))}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <Empty title="No documented claims to verify" />
          )}
        </section>
      )}

      {/* BLOCKERS */}
      {tab === "blockers" && (
        <div className="grid" style={{ gap: 20 }}>
          <section className="card solid" style={{ borderColor: "var(--emerald)" }}>
            <div className="eyebrow" style={{ color: "var(--emerald)" }}>Smallest credible release</div>
            <div style={{ marginTop: 8, fontSize: 14.5 }} className="muted">{dossier?.smallest_credible_release}</div>
          </section>

          {dossier?.largest_blocker && (
            <section className="card" style={{ borderColor: "var(--red)" }}>
              <div className="eyebrow" style={{ color: "var(--red)" }}>Largest blocker</div>
              <div className="row wrap" style={{ gap: 8, marginTop: 8, alignItems: "center" }}>
                <SeverityPill severity={dossier.largest_blocker.severity} />
                <span style={{ fontSize: 15, fontWeight: 600 }}>{dossier.largest_blocker.title}</span>
              </div>
              <div className="muted" style={{ fontSize: 13.5, marginTop: 8 }}>{dossier.largest_blocker.detail}</div>
            </section>
          )}

          <section className="card">
            <div className="section-title">All blockers</div>
            {dossier?.blockers?.length ? (
              <div className="grid" style={{ gap: 12, marginTop: 4 }}>
                {dossier.blockers.map((b: any, i: number) => (
                  <div key={i} className="card solid">
                    <div className="row wrap" style={{ gap: 8, alignItems: "center" }}>
                      <SeverityPill severity={b.severity} />
                      <Pill tone="pill-muted">{String(b.kind).replace(/_/g, " ")}</Pill>
                      <span style={{ fontSize: 14.5, fontWeight: 600 }}>{b.title}</span>
                    </div>
                    <div className="muted" style={{ fontSize: 13.5, marginTop: 8 }}>{b.detail}</div>
                    {(b.evidence || []).length > 0 && (
                      <div className="row wrap" style={{ gap: 4, marginTop: 8 }}>
                        {(b.evidence || []).map((ev: any, j: number) => (
                          <span key={j} className="kbd mono" style={{ fontSize: 11.5 }}>{evidenceLabel(ev)}</span>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            ) : (
              <p className="dim" style={{ fontSize: 13 }}>No blockers detected.</p>
            )}
          </section>
        </div>
      )}

      {/* PLAN */}
      {tab === "plan" && (
        <section className="card">
          <div className="section-title">Completion plan</div>
          {dossier?.completion_plan?.length ? (
            <div className="grid" style={{ gap: 12, marginTop: 4 }}>
              {dossier.completion_plan.map((s: any, i: number) => (
                <div key={i} className="card solid">
                  <div className="between" style={{ alignItems: "flex-start", gap: 12 }}>
                    <div className="row" style={{ gap: 10, alignItems: "center" }}>
                      <span className="mono" style={{ color: "var(--cobalt)", fontWeight: 700 }}>{s.order}.</span>
                      <span style={{ fontSize: 15, fontWeight: 600 }}>{s.title}</span>
                    </div>
                    <div className="row wrap" style={{ gap: 6 }}>
                      {s.severity && <SeverityPill severity={s.severity} />}
                      {s.category && <Pill tone="pill-muted">{String(s.category).replace(/_/g, " ")}</Pill>}
                      {s.estimated_effort && <Pill tone="pill-cobalt">{s.estimated_effort}</Pill>}
                    </div>
                  </div>
                  <div className="muted" style={{ fontSize: 13.5, marginTop: 8 }}>{s.detail}</div>
                  <div className="grid g2" style={{ gap: 10, marginTop: 12 }}>
                    <PlanFact label="Verification" value={s.verification} />
                    <PlanFact label="Completion criteria" value={s.completion_criteria} />
                    <PlanFact label="Rollback" value={s.rollback} />
                    {Array.isArray(s.depends_on) && s.depends_on.length > 0 && (
                      <PlanFact label="Depends on" value={`Step ${s.depends_on.join(", ")}`} />
                    )}
                  </div>
                  {Array.isArray(s.files) && s.files.length > 0 && (
                    <div className="row wrap" style={{ gap: 4, marginTop: 10 }}>
                      {s.files.map((f: any, j: number) => (
                        <span key={j} className="kbd mono" style={{ fontSize: 11.5 }}>{String(f)}</span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <Empty title="No completion plan yet" hint="Re-analyze this project to generate an ordered plan." />
          )}
        </section>
      )}

      {/* REPOSITORY DATA */}
      <section className="card">
        <div className="section-title">Repository</div>
        <div className="grid g2" style={{ gap: 18, marginTop: 4 }}>
          <div>
            <div className="eyebrow">Recent commits</div>
            {(detail.commits || []).length ? (
              <div style={{ marginTop: 6 }}>
                {detail.commits.map((c: any, i: number) => (
                  <div key={i} className="list-row" style={{ alignItems: "flex-start" }}>
                    <span className="kbd mono" style={{ fontSize: 11 }}>{String(c.sha || "").slice(0, 7)}</span>
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ fontSize: 13, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                        {c.message}
                      </div>
                      <div className="dim" style={{ fontSize: 11.5 }}>{c.author}</div>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="dim" style={{ fontSize: 12.5 }}>No commits recorded.</p>
            )}
          </div>

          <div>
            <div className="eyebrow">Branches</div>
            <div className="row wrap" style={{ gap: 6, marginTop: 6 }}>
              {(detail.branches || []).length ? (
                detail.branches.map((b: any, i: number) => (
                  <Pill key={i} tone={b.is_default ? "pill-cobalt" : "pill-muted"}>{b.name}</Pill>
                ))
              ) : (
                <span className="dim" style={{ fontSize: 12.5 }}>No branches.</span>
              )}
            </div>

            <div className="eyebrow" style={{ marginTop: 16 }}>Workflows</div>
            <div className="row wrap" style={{ gap: 6, marginTop: 6 }}>
              {(detail.workflows || []).length ? (
                detail.workflows.map((w: any, i: number) => (
                  <StatusBadge key={i} label={w.name} status={w.last_status || "unknown"} />
                ))
              ) : (
                <span className="dim" style={{ fontSize: 12.5 }}>No workflows.</span>
              )}
            </div>

            <div className="eyebrow" style={{ marginTop: 16 }}>Releases</div>
            <div className="row wrap" style={{ gap: 6, marginTop: 6 }}>
              {(detail.releases || []).length ? (
                detail.releases.map((r: any, i: number) => (
                  <Pill key={i} tone={r.has_assets ? "pill-emerald" : "pill-muted"}>{r.tag || r.name}</Pill>
                ))
              ) : (
                <span className="dim" style={{ fontSize: 12.5 }}>No releases.</span>
              )}
            </div>
          </div>
        </div>

        <div className="eyebrow" style={{ marginTop: 18 }}>Issues</div>
        {(detail.issues || []).length ? (
          <div style={{ marginTop: 6 }}>
            {detail.issues.map((it: any, i: number) => (
              <div key={i} className="list-row">
                <Pill tone={it.is_critical ? "pill-red" : "pill-muted"}>#{it.number}</Pill>
                <span style={{ flex: 1, minWidth: 0, fontSize: 13 }}>{it.title}</span>
                <span className="dim mono" style={{ fontSize: 12 }}>{it.state}</span>
              </div>
            ))}
          </div>
        ) : (
          <p className="dim" style={{ fontSize: 12.5, marginTop: 6 }}>No issues recorded.</p>
        )}
      </section>

      {/* WHY THIS SCORE */}
      {showScoreDrawer && (
        <Drawer title="Why this score?" onClose={() => setShowScoreDrawer(false)}>
          <p className="muted" style={{ fontSize: 13.5 }}>
            The ship score is a weighted blend of the dimensions below. Each component shows the points it contributed.
          </p>
          {dimEntries.length ? (
            <div className="grid" style={{ gap: 16, marginTop: 16 }}>
              {dimEntries.map(([dim, value]: [string, any]) => {
                const v = Number(value) || 0;
                const comps: any[] = scores?.components?.[dim] || [];
                return (
                  <div key={dim} className="card solid">
                    <div className="between" style={{ alignItems: "center" }}>
                      <span style={{ fontSize: 14, fontWeight: 600 }}>{dim.replace(/_/g, " ")}</span>
                      <span className="mono" style={{ color: scoreColor(v), fontWeight: 700 }}>{Math.round(v)}</span>
                    </div>
                    <div style={{ marginTop: 8 }}>
                      <ScoreBar value={v} />
                    </div>
                    {comps.length > 0 && (
                      <div style={{ marginTop: 10 }}>
                        {comps.map((c: any, i: number) => (
                          <div key={i} className="list-row" style={{ alignItems: "flex-start" }}>
                            <span style={{ flex: 1, minWidth: 0, fontSize: 12.5 }}>{c.label}</span>
                            <span
                              className="mono"
                              style={{ fontSize: 12, color: (c.contribution || 0) >= 0 ? "var(--emerald)" : "var(--red)" }}
                            >
                              {(c.contribution || 0) >= 0 ? "+" : ""}
                              {typeof c.contribution === "number" ? c.contribution.toFixed(1) : c.contribution}
                            </span>
                          </div>
                        ))}
                        {comps.map((c: any, i: number) =>
                          c.detail ? (
                            <div key={`d${i}`} className="dim" style={{ fontSize: 11.5, marginTop: 2 }}>
                              {c.label}: {c.detail}
                            </div>
                          ) : null,
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          ) : (
            <p className="dim" style={{ fontSize: 13, marginTop: 16 }}>No score breakdown available. Re-analyze to compute dimensions.</p>
          )}
        </Drawer>
      )}
    </div>
  );
}

function ChipGroup({ label, tone, items }: { label: string; tone: string; items?: any[] }) {
  const list: any[] = Array.isArray(items) ? items : [];
  return (
    <div className="card solid">
      <div className="eyebrow">{label}</div>
      <div className="row wrap" style={{ gap: 6, marginTop: 8 }}>
        {list.length ? (
          list.map((x: any, i: number) => (
            <Pill key={i} tone={tone}>{typeof x === "string" ? x : evidenceLabel(x)}</Pill>
          ))
        ) : (
          <span className="dim" style={{ fontSize: 12.5 }}>None</span>
        )}
      </div>
    </div>
  );
}

function PlanFact({ label, value }: { label: string; value?: any }) {
  if (!value) return null;
  return (
    <div>
      <div className="eyebrow">{label}</div>
      <div className="muted" style={{ fontSize: 13, marginTop: 4 }}>{String(value)}</div>
    </div>
  );
}
