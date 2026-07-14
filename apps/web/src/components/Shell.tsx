"use client";
import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useApp } from "@/components/AppProvider";
import { Icon } from "@/components/icons";
import { api } from "@/lib/api";

const NAV = [
  { href: "/", label: "Today", icon: "today" },
  { href: "/portfolio", label: "Portfolio", icon: "portfolio" },
  { href: "/families", label: "Families", icon: "families" },
  { href: "/build", label: "Build Room", icon: "build" },
  { href: "/ledger", label: "Decision Ledger", icon: "ledger" },
  { href: "/forge", label: "Prompt Forge", icon: "forge" },
  { href: "/releases", label: "Release Center", icon: "releases" },
  { href: "/sources", label: "Sources", icon: "sources" },
  { href: "/settings", label: "Settings", icon: "settings" },
];
const BOTTOM = NAV.slice(0, 4);

export default function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const { scope, setScope, auth, vaultUnlocked, refresh } = useApp();
  const [palette, setPalette] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);

  const isActive = (href: string) => (href === "/" ? path === "/" : path.startsWith(href));
  const title = NAV.find((n) => isActive(n.href))?.label || "CLOSEOUT";

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPalette((p) => !p);
      }
      if (e.key === "Escape") setPalette(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const logout = async () => {
    await api.logout();
    await refresh();
    router.push("/");
  };

  return (
    <div className="app-shell" data-testid="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">C</div>
          <div>
            <div className="brand-name">CLOSEOUT</div>
            <div className="brand-tag">Project Completion Engine</div>
          </div>
        </div>
        {NAV.map((n) => (
          <Link key={n.href} href={n.href} className={`nav-item ${isActive(n.href) ? "active" : ""}`}>
            <span className="ico">
              <Icon name={n.icon} />
            </span>
            {n.label}
          </Link>
        ))}
        <div className="nav-spacer" />
        <button className="nav-item" onClick={() => setPalette(true)} style={{ width: "100%", background: "none", border: 0, textAlign: "left" }}>
          <span className="ico"><Icon name="search" /></span> Command <span className="kbd" style={{ marginLeft: "auto" }}>⌘K</span>
        </button>
        <div className="list-row" style={{ padding: "10px 12px", borderBottom: 0 }}>
          <span className="ico" style={{ color: vaultUnlocked ? "var(--emerald)" : "var(--amber)" }}>
            <Icon name={vaultUnlocked ? "unlock" : "lock"} />
          </span>
          <span className="muted" style={{ fontSize: 13 }}>Vault {vaultUnlocked ? "unlocked" : "locked"}</span>
        </div>
        <div className="row" style={{ padding: "4px 12px 8px", justifyContent: "space-between" }}>
          <span className="dim" style={{ fontSize: 12 }}>{auth?.user?.username}</span>
          <button className="btn btn-ghost btn-sm" onClick={logout}>Sign out</button>
        </div>
      </aside>

      <div className="main">
        <div className="topbar">
          <h1>{title}</h1>
          <div className="row" style={{ marginLeft: "auto", gap: 8 }}>
            <ScopeToggle scope={scope} setScope={setScope} />
            <button className="btn btn-ghost btn-sm" onClick={() => setPalette(true)} aria-label="Command palette">
              <Icon name="search" size={16} />
            </button>
          </div>
        </div>
        {scope === "demo" && (
          <div style={{ padding: "10px 26px 0" }}>
            <div className="demo-ribbon">● DEMONSTRATION DATA — sample repositories, isolated from any connected account.</div>
          </div>
        )}
        <main className="content">{children}</main>
      </div>

      {/* Mobile bottom nav */}
      <nav className="bottom-nav">
        {BOTTOM.map((n) => (
          <Link key={n.href} href={n.href} className={isActive(n.href) ? "active" : ""}>
            <span className="ico"><Icon name={n.icon} size={20} /></span>
            {n.label.split(" ")[0]}
          </Link>
        ))}
        <a className={moreOpen ? "active" : ""} onClick={() => setMoreOpen((m) => !m)} role="button">
          <span className="ico"><Icon name="more" size={20} /></span>
          More
        </a>
      </nav>

      {moreOpen && (
        <div className="overlay" onClick={() => setMoreOpen(false)} style={{ alignItems: "flex-end" }}>
          <div className="card" style={{ margin: 12, width: "100%", borderRadius: 16 }} onClick={(e) => e.stopPropagation()}>
            <div className="grid g2">
              {NAV.slice(4).map((n) => (
                <Link key={n.href} href={n.href} className="btn btn-ghost" onClick={() => setMoreOpen(false)}>
                  <Icon name={n.icon} size={16} /> {n.label}
                </Link>
              ))}
              <button className="btn btn-ghost" onClick={logout}>Sign out</button>
            </div>
          </div>
        </div>
      )}

      {palette && <CommandPalette onClose={() => setPalette(false)} onNav={(h) => { router.push(h); setPalette(false); }} />}
    </div>
  );
}

function ScopeToggle({ scope, setScope }: { scope: string; setScope: (s: "live" | "demo") => void }) {
  return (
    <div className="row" style={{ background: "var(--bg-3)", borderRadius: 999, padding: 3, border: "1px solid var(--sep)" }}>
      {(["live", "demo"] as const).map((s) => (
        <button
          key={s}
          onClick={() => setScope(s)}
          className="btn btn-sm"
          style={{
            border: 0,
            minHeight: 28,
            padding: "4px 12px",
            background: scope === s ? (s === "demo" ? "var(--amber-soft)" : "var(--cobalt-soft)") : "transparent",
            color: scope === s ? (s === "demo" ? "var(--amber)" : "#92b0ff") : "var(--text-2)",
          }}
        >
          {s === "live" ? "Live" : "Demo"}
        </button>
      ))}
    </div>
  );
}

function CommandPalette({ onClose, onNav }: { onClose: () => void; onNav: (href: string) => void }) {
  const [q, setQ] = useState("");
  const [sel, setSel] = useState(0);
  const items = NAV.filter((n) => n.label.toLowerCase().includes(q.toLowerCase()));
  useEffect(() => setSel(0), [q]);
  return (
    <div className="cmdk" onClick={onClose}>
      <div className="cmdk-box" onClick={(e) => e.stopPropagation()}>
        <input
          autoFocus
          className="cmdk-input"
          placeholder="Jump to…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") setSel((s) => Math.min(s + 1, items.length - 1));
            if (e.key === "ArrowUp") setSel((s) => Math.max(s - 1, 0));
            if (e.key === "Enter" && items[sel]) onNav(items[sel].href);
          }}
        />
        <div style={{ maxHeight: 340, overflowY: "auto" }}>
          {items.map((n, i) => (
            <div key={n.href} className={`cmdk-item ${i === sel ? "sel" : ""}`} onMouseEnter={() => setSel(i)} onClick={() => onNav(n.href)}>
              <Icon name={n.icon} size={16} /> {n.label}
            </div>
          ))}
          {items.length === 0 && <div className="cmdk-item dim">No matches</div>}
        </div>
      </div>
    </div>
  );
}
