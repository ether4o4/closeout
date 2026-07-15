"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { api, ApiError } from "@/lib/api";
import { useApp } from "@/components/AppProvider";
import { Pill, Loading, Empty } from "@/components/ui";
import { Icon } from "@/components/icons";
import type { IntentItem, Decision } from "@/lib/types";

const DECISION_STATUSES: string[] = ["proposed", "approved", "rejected", "superseded", "uncertain"];

function statusTone(status?: string | null): string {
  switch ((status || "").toLowerCase()) {
    case "approved":
      return "pill-emerald";
    case "rejected":
      return "pill-red";
    case "proposed":
      return "pill-cobalt";
    case "uncertain":
      return "pill-amber";
    case "superseded":
      return "pill-muted";
    default:
      return "pill-muted";
  }
}

function confidenceTone(confidence?: string | null): string {
  switch ((confidence || "").toLowerCase()) {
    case "high":
      return "pill-emerald";
    case "medium":
      return "pill-cobalt";
    case "low":
      return "pill-amber";
    default:
      return "pill-muted";
  }
}

function errMessage(e: unknown, fallback: string): string {
  if (e instanceof ApiError) return e.status === 423 ? "Unlock the vault in Settings" : e.message;
  return fallback;
}

interface RelatedDecision {
  decision_id?: number;
  statement: string;
  status: string;
  similarity: number;
  warning: string;
}

interface CheckResult {
  has_conflict: boolean;
  related_decisions: RelatedDecision[];
}

export default function LedgerPage() {
  const { demo } = useApp();

  const [intent, setIntent] = useState<IntentItem[] | null>(null);
  const [decisions, setDecisions] = useState<Decision[] | null>(null);

  const [confirmBusy, setConfirmBusy] = useState<number | null>(null);
  const [intentErr, setIntentErr] = useState<Record<number, string>>({});

  // decision ledger search (client filter)
  const [query, setQuery] = useState("");

  // add-decision form
  const [newStatement, setNewStatement] = useState("");
  const [newStatus, setNewStatus] = useState("approved");
  const [newReasoning, setNewReasoning] = useState("");
  const [addBusy, setAddBusy] = useState(false);
  const [addErr, setAddErr] = useState("");

  // contradiction check
  const [checkText, setCheckText] = useState("");
  const [checkBusy, setCheckBusy] = useState(false);
  const [checkErr, setCheckErr] = useState("");
  const [checkResult, setCheckResult] = useState<CheckResult | null>(null);

  const loadIntent = useCallback(async () => {
    try {
      const list = await api.get<IntentItem[]>(`/intent/items?demo=${demo}&only_unreviewed=true`);
      setIntent(Array.isArray(list) ? list : []);
    } catch {
      setIntent([]);
    }
  }, [demo]);

  const loadDecisions = useCallback(async () => {
    try {
      const list = await api.get<Decision[]>(`/decisions?demo=${demo}`);
      setDecisions(Array.isArray(list) ? list : []);
    } catch {
      setDecisions([]);
    }
  }, [demo]);

  useEffect(() => {
    setIntent(null);
    setDecisions(null);
    setIntentErr({});
    setCheckResult(null);
    loadIntent();
    loadDecisions();
  }, [loadIntent, loadDecisions]);

  async function confirmIntent(id: number, status: string) {
    setConfirmBusy(id);
    setIntentErr((p: Record<number, string>) => ({ ...p, [id]: "" }));
    try {
      await api.post(`/intent/items/${id}/confirm`, { status });
      await Promise.all([loadIntent(), loadDecisions()]);
    } catch (e) {
      setIntentErr((p: Record<number, string>) => ({ ...p, [id]: errMessage(e, "Could not confirm this item") }));
    } finally {
      setConfirmBusy(null);
    }
  }

  async function addDecision(e: React.FormEvent) {
    e.preventDefault();
    if (!newStatement.trim()) return;
    setAddBusy(true);
    setAddErr("");
    try {
      await api.post("/decisions", {
        statement: newStatement.trim(),
        status: newStatus,
        reasoning: newReasoning.trim() || undefined,
      });
      setNewStatement("");
      setNewReasoning("");
      setNewStatus("approved");
      await loadDecisions();
    } catch (e) {
      setAddErr(errMessage(e, "Could not record this decision"));
    } finally {
      setAddBusy(false);
    }
  }

  async function runCheck(e: React.FormEvent) {
    e.preventDefault();
    const text = checkText.trim();
    if (!text) return;
    setCheckBusy(true);
    setCheckErr("");
    setCheckResult(null);
    try {
      const res = await api.post<CheckResult>(
        `/decisions/check?statement=${encodeURIComponent(text)}&demo=${demo}`,
      );
      setCheckResult({
        has_conflict: !!res?.has_conflict,
        related_decisions: Array.isArray(res?.related_decisions) ? res.related_decisions : [],
      });
    } catch (e) {
      setCheckErr(errMessage(e, "Could not check the ledger"));
    } finally {
      setCheckBusy(false);
    }
  }

  const filteredDecisions = useMemo(() => {
    const list = decisions || [];
    const needle = query.trim().toLowerCase();
    if (!needle) return list;
    return list.filter(
      (d: Decision) =>
        d.statement.toLowerCase().includes(needle) ||
        (d.reasoning || "").toLowerCase().includes(needle) ||
        (d.status || "").toLowerCase().includes(needle),
    );
  }, [decisions, query]);

  if (intent === null || decisions === null) return <Loading label="Loading the ledger…" />;

  const totalDecisions = decisions.length;
  const settled = decisions.filter((d: Decision) => d.status === "approved").length;

  return (
    <div className="grid" style={{ gap: 20 }}>
      {/* Header */}
      <div className="between wrap" style={{ gap: 12, alignItems: "flex-end" }}>
        <div>
          <div className="eyebrow row" style={{ gap: 8, color: "var(--cobalt)" }}>
            <Icon name="ledger" size={16} /> Record of intent
          </div>
          <h1 className="h-hero" style={{ marginTop: 6 }}>Decision Ledger</h1>
        </div>
        <div className="row wrap mono" style={{ gap: 8, color: "var(--text-3)", fontSize: 13 }}>
          <span>{intent.length} to review</span>
          <span>·</span>
          <span>{totalDecisions} {totalDecisions === 1 ? "decision" : "decisions"}</span>
          <span>·</span>
          <span style={{ color: "var(--emerald)" }}>{settled} settled</span>
        </div>
      </div>

      {/* ---- Section 1: Extracted intent — needs review ---- */}
      <section className="card" style={{ padding: 20 }}>
        <div className="between wrap" style={{ gap: 10, alignItems: "flex-start" }}>
          <div className="eyebrow" style={{ color: "var(--amber)" }}>Extracted intent — needs review</div>
          <Pill tone="pill-amber">{intent.length} pending</Pill>
        </div>
        <p className="muted" style={{ marginTop: 8, fontSize: 13.5, maxWidth: 720, lineHeight: 1.6 }}>
          Not every idea is a decision — confirm what was actually settled. Approving an item records it
          in the ledger below; reject, supersede, or flag as uncertain to clear the queue without
          committing to anything.
        </p>

        {intent.length === 0 ? (
          <div style={{ marginTop: 14 }}>
            <Empty
              title="Nothing waiting for review"
              hint="Extracted intent from imported conversations and notes appears here until you confirm it."
            />
          </div>
        ) : (
          <div className="grid" style={{ gap: 12, marginTop: 14 }}>
            {intent.map((item: IntentItem) => {
              const busy = confirmBusy === item.id;
              return (
                <div key={item.id} className="card solid" style={{ padding: 16 }}>
                  <div className="between wrap" style={{ gap: 10, alignItems: "flex-start" }}>
                    <div style={{ minWidth: 0, flex: 1 }}>
                      <div style={{ fontSize: 14.5, fontWeight: 560, lineHeight: 1.5 }}>{item.statement}</div>
                      <div className="row wrap" style={{ gap: 6, marginTop: 10 }}>
                        <Pill tone="pill-cobalt">{item.category}</Pill>
                        <Pill tone={statusTone(item.status)}>{item.status}</Pill>
                        {item.confidence && (
                          <Pill tone={confidenceTone(item.confidence)}>{item.confidence} confidence</Pill>
                        )}
                        {item.project_hint && (
                          <Pill tone="pill-muted">
                            <span className="row" style={{ gap: 6 }}>
                              <Icon name="portfolio" size={12} />
                              {item.project_hint}
                            </span>
                          </Pill>
                        )}
                      </div>
                    </div>
                  </div>

                  {item.signals && item.signals.length > 0 && (
                    <div className="row wrap" style={{ gap: 6, marginTop: 10 }}>
                      {item.signals.map((s: string, i: number) => (
                        <span key={i} className="kbd">{s}</span>
                      ))}
                    </div>
                  )}

                  <div className="hr" style={{ margin: "12px 0" }} />

                  <div className="row wrap" style={{ gap: 8 }}>
                    <button
                      className="btn btn-primary btn-sm"
                      disabled={busy}
                      onClick={() => confirmIntent(item.id, "approved")}
                    >
                      Approve
                    </button>
                    <button
                      className="btn btn-ghost btn-sm"
                      disabled={busy}
                      onClick={() => confirmIntent(item.id, "rejected")}
                    >
                      Reject
                    </button>
                    <button
                      className="btn btn-ghost btn-sm"
                      disabled={busy}
                      onClick={() => confirmIntent(item.id, "superseded")}
                    >
                      Mark superseded
                    </button>
                    <button
                      className="btn btn-ghost btn-sm"
                      disabled={busy}
                      onClick={() => confirmIntent(item.id, "uncertain")}
                    >
                      Uncertain
                    </button>
                    {busy && <span className="spinner" style={{ alignSelf: "center" }} />}
                  </div>

                  {intentErr[item.id] && (
                    <div className="err" style={{ marginTop: 8, fontSize: 12 }}>{intentErr[item.id]}</div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* ---- Contradiction check ---- */}
      <section className="card" style={{ padding: 20 }}>
        <div className="eyebrow" style={{ color: "var(--cobalt)" }}>Contradiction check</div>
        <p className="muted" style={{ marginTop: 8, fontSize: 13.5, maxWidth: 720, lineHeight: 1.6 }}>
          Before reopening a settled question, check whether it overlaps an existing decision. This warns
          you when a proposed statement conflicts with something already approved or rejected.
        </p>
        <form onSubmit={runCheck} className="row wrap" style={{ gap: 8, marginTop: 12, alignItems: "flex-end" }}>
          <label className="field" style={{ flex: 1, minWidth: 240 }}>
            <span className="lab">Proposed statement</span>
            <input
              className="input"
              placeholder="e.g. We should switch the API to GraphQL"
              value={checkText}
              onChange={(e: React.ChangeEvent<HTMLInputElement>) => setCheckText(e.target.value)}
            />
          </label>
          <button className="btn btn-primary" type="submit" disabled={checkBusy || !checkText.trim()}>
            {checkBusy ? "Checking…" : "Check ledger"}
          </button>
        </form>
        {checkErr && <div className="err" style={{ marginTop: 8, fontSize: 12 }}>{checkErr}</div>}

        {checkResult && (
          <div style={{ marginTop: 14 }}>
            {!checkResult.has_conflict ? (
              <div className="card solid" style={{ padding: 14, borderColor: "var(--emerald)" }}>
                <div className="row" style={{ gap: 8 }}>
                  <Pill tone="pill-emerald">No conflict</Pill>
                  <span className="muted" style={{ fontSize: 13 }}>
                    Nothing in the ledger overlaps this statement — safe to proceed.
                  </span>
                </div>
              </div>
            ) : (
              <div className="grid" style={{ gap: 10 }}>
                <div className="row" style={{ gap: 8 }}>
                  <Pill tone="pill-red">Conflict detected</Pill>
                  <span className="muted" style={{ fontSize: 13 }}>
                    Overlaps {checkResult.related_decisions.length}{" "}
                    settled {checkResult.related_decisions.length === 1 ? "decision" : "decisions"}.
                  </span>
                </div>
                {checkResult.related_decisions.map((r: RelatedDecision, i: number) => {
                  const severe = r.similarity >= 0.7;
                  return (
                    <div
                      key={i}
                      className="card solid"
                      style={{ padding: 14, borderColor: severe ? "var(--red)" : "var(--amber)" }}
                    >
                      <div className="between wrap" style={{ gap: 8, alignItems: "flex-start" }}>
                        <div style={{ fontSize: 13.5, fontWeight: 540, lineHeight: 1.5, minWidth: 0, flex: 1 }}>
                          {r.statement}
                        </div>
                        <div className="row" style={{ gap: 6, flexShrink: 0 }}>
                          <Pill tone={statusTone(r.status)}>{r.status}</Pill>
                          <span className="mono dim" style={{ fontSize: 12 }}>
                            {Math.round((r.similarity || 0) * 100)}% match
                          </span>
                        </div>
                      </div>
                      <div
                        className="muted"
                        style={{ marginTop: 8, fontSize: 12.5, color: severe ? "var(--red)" : "var(--amber)" }}
                      >
                        {r.warning}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}
      </section>

      {/* ---- Add decision ---- */}
      <section className="card" style={{ padding: 20 }}>
        <div className="eyebrow" style={{ color: "var(--emerald)" }}>Record a decision</div>
        <form onSubmit={addDecision} className="grid" style={{ gap: 12, marginTop: 12 }}>
          <label className="field">
            <span className="lab">Statement</span>
            <textarea
              className="input"
              rows={3}
              placeholder="What was settled? e.g. Ship the CLI before the web dashboard."
              value={newStatement}
              onChange={(e: React.ChangeEvent<HTMLTextAreaElement>) => setNewStatement(e.target.value)}
            />
          </label>
          <div className="grid g2" style={{ gap: 12 }}>
            <label className="field">
              <span className="lab">Status</span>
              <select
                className="select"
                value={newStatus}
                onChange={(e: React.ChangeEvent<HTMLSelectElement>) => setNewStatus(e.target.value)}
              >
                {DECISION_STATUSES.map((s: string) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            </label>
            <label className="field">
              <span className="lab">Reasoning (optional)</span>
              <input
                className="input"
                placeholder="Why this call was made"
                value={newReasoning}
                onChange={(e: React.ChangeEvent<HTMLInputElement>) => setNewReasoning(e.target.value)}
              />
            </label>
          </div>
          <div className="row between wrap" style={{ gap: 10 }}>
            {addErr ? <span className="err" style={{ fontSize: 12 }}>{addErr}</span> : <span />}
            <button className="btn btn-primary" type="submit" disabled={addBusy || !newStatement.trim()}>
              {addBusy ? "Recording…" : "Record decision"}
            </button>
          </div>
        </form>
      </section>

      {/* ---- Section 2: Decision ledger ---- */}
      <section className="card" style={{ padding: 20 }}>
        <div className="between wrap" style={{ gap: 10, alignItems: "flex-end" }}>
          <div className="eyebrow">Decision ledger</div>
          <label className="field" style={{ minWidth: 220 }}>
            <span className="lab">Search</span>
            <input
              className="input"
              placeholder="Filter decisions…"
              value={query}
              onChange={(e: React.ChangeEvent<HTMLInputElement>) => setQuery(e.target.value)}
            />
          </label>
        </div>

        {totalDecisions === 0 ? (
          <div style={{ marginTop: 14 }}>
            <Empty
              title="No decisions recorded yet"
              hint="Approve extracted intent above or record a decision to build the ledger."
            />
          </div>
        ) : filteredDecisions.length === 0 ? (
          <div style={{ marginTop: 14 }}>
            <Empty title="No decisions match your search" hint="Clear the search box to see every decision." />
          </div>
        ) : (
          <div className="grid" style={{ gap: 10, marginTop: 14 }}>
            {filteredDecisions.map((d: Decision) => (
              <div key={d.id} className="card solid" style={{ padding: 16 }}>
                <div className="between wrap" style={{ gap: 10, alignItems: "flex-start" }}>
                  <div style={{ fontSize: 14.5, fontWeight: 560, lineHeight: 1.5, minWidth: 0, flex: 1 }}>
                    {d.statement}
                  </div>
                  <div className="row wrap" style={{ gap: 6, flexShrink: 0 }}>
                    <Pill tone={statusTone(d.status)}>{d.status}</Pill>
                    {d.implemented && <Pill tone="pill-emerald">implemented</Pill>}
                  </div>
                </div>

                {d.reasoning && (
                  <p className="muted" style={{ marginTop: 8, fontSize: 13, lineHeight: 1.55 }}>{d.reasoning}</p>
                )}

                <div className="row wrap dim" style={{ gap: 12, marginTop: 10, fontSize: 12.5, alignItems: "center" }}>
                  {d.source && (
                    <span className="mono">source: {d.source}</span>
                  )}
                  {d.repository_id != null && (
                    <Link href={`/portfolio/${d.repository_id}`} className="row" style={{ gap: 6 }}>
                      <Icon name="portfolio" size={12} /> repository
                    </Link>
                  )}
                  {d.family_id != null && (
                    <Link href={`/families/${d.family_id}`} className="row" style={{ gap: 6 }}>
                      <Icon name="families" size={12} /> family
                    </Link>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
