"use client";
import React, { useState } from "react";
import { api, ApiError } from "@/lib/api";

const QUESTIONS = [
  "What have I already built?",
  "Which projects are actually the same product?",
  "Which project is closest to releasable?",
  "What exact sequence of actions will ship it?",
];

export default function Onboarding({ ownerExists, onDone }: { ownerExists: boolean; onDone: () => void }) {
  const [mode, setMode] = useState<"register" | "login">(ownerExists ? "login" : "register");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [display, setDisplay] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const submit = async () => {
    setErr("");
    if (mode === "register") {
      if (password.length < 8) return setErr("Password must be at least 8 characters.");
      if (password !== confirm) return setErr("Passwords do not match.");
    }
    setBusy(true);
    try {
      if (mode === "register") await api.register(username, password, display || username);
      else await api.login(username, password);
      onDone();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ minHeight: "100vh", display: "grid", gridTemplateColumns: "1.1fr 0.9fr" }} className="onboard">
      <div style={{ padding: "8vh 6vw", display: "flex", flexDirection: "column", justifyContent: "center", borderRight: "1px solid var(--sep)" }}>
        <div className="row" style={{ gap: 12, marginBottom: 28 }}>
          <div className="brand-mark" style={{ width: 40, height: 40, fontSize: 16 }}>C</div>
          <div>
            <div style={{ fontWeight: 700, letterSpacing: "0.08em" }}>CLOSEOUT</div>
            <div className="dim" style={{ fontSize: 12 }}>The Project Completion Engine</div>
          </div>
        </div>
        <h1 className="h-hero" style={{ maxWidth: 460 }}>
          Know what exists. Know what works. Ship the right thing.
        </h1>
        <p className="muted" style={{ marginTop: 18, maxWidth: 440, fontSize: 15 }}>
          CLOSEOUT inspects your repositories and source material, reconstructs intent, compares claims against
          implementation, and tells you — with evidence — which project to finish next and exactly how.
        </p>
        <div className="grid g2" style={{ marginTop: 30, maxWidth: 500 }}>
          {QUESTIONS.map((q, i) => (
            <div key={i} className="card solid" style={{ padding: 14 }}>
              <div style={{ color: "var(--cobalt)", fontWeight: 700, fontSize: 13 }}>0{i + 1}</div>
              <div style={{ marginTop: 6, fontSize: 13.5 }}>{q}</div>
            </div>
          ))}
        </div>
      </div>

      <div style={{ padding: "8vh 5vw", display: "flex", flexDirection: "column", justifyContent: "center" }}>
        <div className="card" style={{ maxWidth: 380, width: "100%", margin: "0 auto" }}>
          <div className="eyebrow">{mode === "register" ? "Step 1 · Create the owner account" : "Welcome back"}</div>
          <h2 style={{ fontSize: 21, margin: "8px 0 4px" }}>{mode === "register" ? "Create owner account" : "Sign in"}</h2>
          <p className="muted" style={{ fontSize: 13, marginBottom: 18 }}>
            {mode === "register"
              ? "Local-first. Argon2id password hashing. No cloud account required."
              : "Local owner account."}
          </p>

          <div className="grid" style={{ gap: 12 }}>
            <label className="field">
              <span className="lab">Username</span>
              <input className="input" data-testid="onb-username" value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" />
            </label>
            {mode === "register" && (
              <label className="field">
                <span className="lab">Display name (optional)</span>
                <input className="input" value={display} onChange={(e) => setDisplay(e.target.value)} />
              </label>
            )}
            <label className="field">
              <span className="lab">Password</span>
              <input className="input" data-testid="onb-password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete={mode === "register" ? "new-password" : "current-password"} onKeyDown={(e) => e.key === "Enter" && mode === "login" && submit()} />
            </label>
            {mode === "register" && (
              <label className="field">
                <span className="lab">Confirm password</span>
                <input className="input" data-testid="onb-confirm" type="password" value={confirm} onChange={(e) => setConfirm(e.target.value)} onKeyDown={(e) => e.key === "Enter" && submit()} />
              </label>
            )}
            {err && <div className="pill pill-red" style={{ justifyContent: "center" }}>{err}</div>}
            <button className="btn btn-primary" data-testid="onb-submit" onClick={submit} disabled={busy || !username || !password}>
              {busy ? <span className="spinner" /> : mode === "register" ? "Create account" : "Sign in"}
            </button>
          </div>
          {!ownerExists && mode === "login" && (
            <p className="dim" style={{ fontSize: 12, marginTop: 14, textAlign: "center" }}>
              No owner yet — <a style={{ color: "var(--cobalt)" }} onClick={() => setMode("register")}>create one</a>.
            </p>
          )}
          {ownerExists && (
            <p className="dim" style={{ fontSize: 12, marginTop: 14, textAlign: "center" }}>
              Passkey support and additional users can be configured after sign-in.
            </p>
          )}
        </div>
      </div>
      <style>{`@media (max-width: 860px){ .onboard{ grid-template-columns: 1fr !important; } .onboard > div:first-child{ border-right:0 !important; padding: 6vh 8vw !important; } }`}</style>
    </div>
  );
}
