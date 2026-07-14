"use client";
import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useApp } from "@/components/AppProvider";
import { api } from "@/lib/api";
import type { TodayData } from "@/lib/types";
import { scoreColor } from "@/lib/types";
import { Empty, Loading, ScoreRing, SeverityPill } from "@/components/ui";

export default function TodayPage() {
  const { demo } = useApp();
  const [data, setData] = useState<TodayData | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    api
      .get<TodayData>(`/today?demo=${demo}`)
      .then(setData)
      .catch(() => setData(null))
      .finally(() => setLoading(false));
  }, [demo]);

  if (loading) return <Loading />;
  const ship = data?.ship_next;

  if (!ship) {
    return (
      <Empty
        title="Nothing to ship yet"
        hint={
          demo
            ? "Enable the demonstration workspace from Sources to explore CLOSEOUT with sample repositories."
            : "Connect a source and run your first scan from the Sources tab, or switch to Demo to explore with sample data."
        }
      />
    );
  }

  return (
    <div className="grid" style={{ gap: 20 }}>
      {/* SHIP NEXT — dominant */}
      <section className="card" style={{ padding: 24, borderColor: "var(--sep-strong)" }}>
        <div className="between" style={{ alignItems: "flex-start" }}>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div className="eyebrow" style={{ color: "var(--cobalt)" }}>Ship Next · recommended project</div>
            <h1 className="h-hero" style={{ marginTop: 8 }}>{ship.name}</h1>
            <div className="row wrap" style={{ gap: 8, marginTop: 12 }}>
              <span className="pill pill-cobalt">{ship.stage}</span>
              {ship.estimated_work && <span className="pill">≈ {ship.estimated_work} remaining</span>}
            </div>
            <p className="muted" style={{ marginTop: 16, maxWidth: 640, fontSize: 14.5 }}>{ship.why}</p>
          </div>
          <ScoreRing score={ship.ship_score} size={112} />
        </div>

        <div className="grid g2" style={{ marginTop: 20, gap: 14 }}>
          <div className="card solid">
            <div className="eyebrow" style={{ color: "var(--red)" }}>Largest blocker</div>
            <div style={{ marginTop: 8, fontSize: 14.5, fontWeight: 560 }}>{ship.largest_blocker}</div>
          </div>
          <div className="card solid">
            <div className="eyebrow" style={{ color: "var(--emerald)" }}>Smallest credible release</div>
            <div style={{ marginTop: 8, fontSize: 13.5 }} className="muted">{ship.smallest_release}</div>
          </div>
        </div>

        <div className="row" style={{ marginTop: 20, gap: 10 }}>
          <Link href={`/portfolio/${ship.repository_id}`} className="btn btn-primary">
            Open project dossier →
          </Link>
          <Link href={`/build?repo=${ship.repository_id}`} className="btn btn-ghost">
            Take it to the Build Room
          </Link>
        </div>
      </section>

      {/* ONE Next Action */}
      {data?.next_action && (
        <section className="card">
          <div className="eyebrow">One next action</div>
          <div className="between" style={{ marginTop: 12, alignItems: "flex-start" }}>
            <div style={{ flex: 1 }}>
              <div style={{ fontSize: 17, fontWeight: 600 }}>{data.next_action.title}</div>
              {data.next_action.detail && (
                <p className="muted" style={{ marginTop: 8, fontSize: 14, maxWidth: 660 }}>{data.next_action.detail}</p>
              )}
              <div className="row wrap" style={{ marginTop: 10, gap: 8 }}>
                {data.next_action.category && <span className="pill pill-muted">{data.next_action.category}</span>}
                {data.next_action.estimated_effort && <span className="pill">{data.next_action.estimated_effort}</span>}
              </div>
            </div>
            <Link href={`/forge?repo=${data.next_action.repository_id}`} className="btn btn-sm">
              Forge a prompt
            </Link>
          </div>
        </section>
      )}

      <div className="grid g2" style={{ gap: 20 }}>
        {/* Changes since last scan */}
        <section className="card">
          <div className="section-title">Changes since last scan</div>
          {data?.changes_since_scan?.readiness_changes?.length ? (
            <div>
              {data.changes_since_scan.readiness_changes.map((c: any) => (
                <div key={c.repository_id} className="list-row">
                  <span style={{ flex: 1 }}>{c.name}</span>
                  <span className="mono" style={{ color: c.delta >= 0 ? "var(--emerald)" : "var(--red)" }}>
                    {c.delta >= 0 ? "+" : ""}
                    {c.delta} → {Math.round(c.ship_score)}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <p className="dim" style={{ fontSize: 13 }}>No readiness changes since the previous scan.</p>
          )}
        </section>

        {/* Portfolio risk */}
        <section className="card">
          <div className="section-title" style={{ color: "var(--red)" }}>Portfolio risk</div>
          {data?.portfolio_risk?.length ? (
            <div>
              {data.portfolio_risk.map((r, i) => (
                <div key={i} className="list-row">
                  <SeverityPill severity={r.severity} />
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ fontSize: 13.5 }}>{r.detail || r.kind.replace(/_/g, " ")}</div>
                    <div className="dim" style={{ fontSize: 12 }}>{r.name}</div>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p className="dim" style={{ fontSize: 13 }}>No serious concerns detected.</p>
          )}
        </section>
      </div>
    </div>
  );
}
