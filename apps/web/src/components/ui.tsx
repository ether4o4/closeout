"use client";
import React from "react";
import { scoreColor, STAGE_COLORS, STATUS_COLORS } from "@/lib/types";

export function Pill({ children, tone, className = "" }: { children: React.ReactNode; tone?: string; className?: string }) {
  return <span className={`pill ${tone || "pill-muted"} ${className}`}>{children}</span>;
}

export function StageBadge({ stage }: { stage: string }) {
  return <Pill tone={STAGE_COLORS[stage] || "pill-muted"}>{stage}</Pill>;
}

export function StatusBadge({ label, status }: { label: string; status: string }) {
  return (
    <Pill tone={STATUS_COLORS[status] || "pill-muted"} className="dot">
      {label}: {status}
    </Pill>
  );
}

export function SeverityPill({ severity }: { severity: string }) {
  const tone =
    severity === "critical" || severity === "high" ? "pill-red" : severity === "medium" ? "pill-amber" : "pill-muted";
  return <Pill tone={tone}>{severity}</Pill>;
}

export function ScoreBar({ value, color }: { value: number; color?: string }) {
  return (
    <div className="scorebar">
      <span style={{ width: `${Math.max(0, Math.min(100, value))}%`, background: color || scoreColor(value) }} />
    </div>
  );
}

export function ScoreRing({ score, size = 96 }: { score?: number | null; size?: number }) {
  const s = score ?? 0;
  const color = scoreColor(score);
  const deg = (s / 100) * 360;
  return (
    <div
      style={{
        width: size,
        height: size,
        borderRadius: "50%",
        background: `conic-gradient(${color} ${deg}deg, var(--bg-3) ${deg}deg)`,
        display: "grid",
        placeItems: "center",
        flexShrink: 0,
      }}
    >
      <div
        style={{
          width: size - 16,
          height: size - 16,
          borderRadius: "50%",
          background: "var(--bg-1)",
          display: "grid",
          placeItems: "center",
        }}
      >
        <div style={{ textAlign: "center" }}>
          <div style={{ fontSize: size * 0.3, fontWeight: 700, color, lineHeight: 1 }}>
            {score == null ? "—" : Math.round(s)}
          </div>
          <div style={{ fontSize: 9, color: "var(--text-3)", letterSpacing: "0.08em" }}>SHIP</div>
        </div>
      </div>
    </div>
  );
}

export function Stat({ label, value, tone }: { label: string; value: React.ReactNode; tone?: string }) {
  return (
    <div className="card solid" style={{ padding: 16 }}>
      <div className="eyebrow" style={{ marginBottom: 8 }}>
        {label}
      </div>
      <div style={{ fontSize: 26, fontWeight: 700, color: tone || "var(--text-0)", letterSpacing: "-0.02em" }}>{value}</div>
    </div>
  );
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="row" style={{ padding: 40, justifyContent: "center", color: "var(--text-3)" }}>
      <div className="spinner" /> <span style={{ marginLeft: 10 }}>{label}</span>
    </div>
  );
}

export function Empty({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className="card" style={{ textAlign: "center", padding: "40px 20px" }}>
      <div style={{ fontSize: 15, fontWeight: 600 }}>{title}</div>
      {hint && (
        <div className="muted" style={{ marginTop: 8, fontSize: 13.5 }}>
          {hint}
        </div>
      )}
    </div>
  );
}

export function Drawer({ children, onClose, title }: { children: React.ReactNode; onClose: () => void; title?: string }) {
  return (
    <div className="overlay" onClick={onClose}>
      <div className="drawer" onClick={(e) => e.stopPropagation()}>
        <div className="between" style={{ marginBottom: 16 }}>
          <h2 style={{ fontSize: 18 }}>{title}</h2>
          <button className="btn btn-ghost btn-sm" onClick={onClose}>
            Close
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function EvidencePill({ supports }: { supports: boolean }) {
  return <Pill tone={supports ? "pill-emerald" : "pill-muted"}>{supports ? "evidence" : "no evidence"}</Pill>;
}

const TRUTH_TONE: Record<string, string> = {
  verified_working: "pill-emerald",
  present_unverified: "pill-cobalt",
  partially_implemented: "pill-amber",
  interface_only: "pill-amber",
  documentation_only: "pill-red",
  missing: "pill-red",
  superseded_elsewhere: "pill-muted",
};
export function TruthPill({ truth }: { truth: string }) {
  return <Pill tone={TRUTH_TONE[truth] || "pill-muted"}>{truth.replace(/_/g, " ")}</Pill>;
}

const CLAIM_TONE: Record<string, string> = {
  verified: "pill-emerald",
  plausible_unverified: "pill-cobalt",
  partial: "pill-amber",
  unsupported: "pill-red",
  contradicted: "pill-red",
};
export function ClaimPill({ status }: { status: string }) {
  return <Pill tone={CLAIM_TONE[status] || "pill-muted"}>{status.replace(/_/g, " ")}</Pill>;
}

export function DiffView({ diff }: { diff: string }) {
  return (
    <pre className="diff">
      {diff.split("\n").map((line, i) => {
        let cls = "";
        if (line.startsWith("+") && !line.startsWith("+++")) cls = "add";
        else if (line.startsWith("-") && !line.startsWith("---")) cls = "del";
        else if (line.startsWith("@@")) cls = "hunk";
        return (
          <div key={i} className={cls}>
            {line || " "}
          </div>
        );
      })}
    </pre>
  );
}
