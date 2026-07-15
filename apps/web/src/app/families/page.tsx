"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { api, ApiError } from "@/lib/api";
import { useApp } from "@/components/AppProvider";
import { Pill, Loading, Empty } from "@/components/ui";
import { Icon } from "@/components/icons";

function confidenceTone(confidence?: string): string {
  const c = (confidence || "").toLowerCase();
  if (c === "high") return "pill-emerald";
  if (c === "medium") return "pill-cobalt";
  if (c === "low") return "pill-amber";
  return "pill-muted";
}

export default function FamiliesPage() {
  const { demo } = useApp();
  const [families, setFamilies] = useState<any[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    setFamilies(null);
    setError(null);
    api
      .get<any>(`/families?demo=${demo}`)
      .then((res: any) => {
        if (!alive) return;
        setFamilies(Array.isArray(res?.families) ? res.families : []);
      })
      .catch((e: any) => {
        if (!alive) return;
        setError(e instanceof ApiError ? e.message : "Failed to load families.");
        setFamilies([]);
      });
    return () => {
      alive = false;
    };
  }, [demo]);

  return (
    <div className="grid" style={{ gap: 20 }}>
      <div className="between wrap" style={{ gap: 12 }}>
        <div>
          <div className="eyebrow">Portfolio</div>
          <h1 className="h-hero">Project Families</h1>
        </div>
        <Pill tone="pill-muted">
          <span className="row" style={{ gap: 6 }}>
            <Icon name="families" size={14} />
            {families ? `${families.length} detected` : "—"}
          </span>
        </Pill>
      </div>

      <div className="card">
        <div className="eyebrow" style={{ marginBottom: 8 }}>
          What is a family?
        </div>
        <p className="muted" style={{ margin: 0, lineHeight: 1.6 }}>
          A project family groups repositories that are really the same product wearing different
          clothes — rewrites, framework variants, feature splits, and forks that drifted apart.
          Grouping them exposes duplicated effort, surfaces reusable components, and helps you decide
          which incarnation is worth shipping.
        </p>
      </div>

      {error && (
        <div className="card err" role="alert" style={{ padding: 14 }}>
          <span className="mono">{error}</span>
        </div>
      )}

      {families === null ? (
        <Loading label="Detecting families…" />
      ) : families.length === 0 ? (
        <Empty
          title="No project families detected — run a scan or enable the demo workspace."
          hint="Families appear once two or more repositories are matched as the same underlying product."
        />
      ) : (
        <div className="grid g2">
          {families.map((f: any) => {
            const components: string[] = Array.isArray(f?.reusable_components)
              ? f.reusable_components
              : [];
            return (
              <Link
                key={f.id}
                href={`/families/${f.id}`}
                className="card card-hover"
                style={{ textDecoration: "none", color: "inherit", display: "block" }}
              >
                <div className="between wrap" style={{ gap: 8, alignItems: "flex-start" }}>
                  <h4 style={{ margin: 0, fontSize: 17, letterSpacing: "-0.01em" }}>
                    {f.canonical_name || "Unnamed family"}
                  </h4>
                  {f.confidence && (
                    <Pill tone={confidenceTone(f.confidence)}>{f.confidence} confidence</Pill>
                  )}
                </div>

                <p
                  className="muted"
                  style={{
                    margin: "8px 0 0",
                    lineHeight: 1.55,
                    display: "-webkit-box",
                    WebkitLineClamp: 2,
                    WebkitBoxOrient: "vertical",
                    overflow: "hidden",
                  }}
                >
                  {f.purpose || "No purpose recorded yet."}
                </p>

                <div className="row wrap" style={{ gap: 6, marginTop: 12 }}>
                  <Pill tone="pill-cobalt">
                    {f.member_count ?? 0} member{f.member_count === 1 ? "" : "s"}
                  </Pill>
                  {components.slice(0, 6).map((c: string, i: number) => (
                    <Pill key={i} tone="pill-muted" className="mono">
                      {c}
                    </Pill>
                  ))}
                  {components.length > 6 && (
                    <Pill tone="pill-muted">+{components.length - 6} more</Pill>
                  )}
                </div>
              </Link>
            );
          })}
        </div>
      )}
    </div>
  );
}
