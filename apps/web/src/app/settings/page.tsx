"use client";

import React, { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useApp } from "@/components/AppProvider";
import { Loading, Empty, Pill, SeverityPill, Stat } from "@/components/ui";
import { Icon } from "@/components/icons";

// ---- helpers ---------------------------------------------------------------

function errMessage(e: unknown, fallback: string): string {
  if (e instanceof ApiError) return e.status === 423 ? "Unlock the vault in Settings" : e.message;
  return fallback;
}

function fmtWhen(v?: string | null): string {
  if (!v) return "—";
  const d = new Date(v);
  if (isNaN(d.getTime())) return String(v);
  return d.toLocaleString();
}

function humanize(s: string): string {
  return (s || "").replace(/_/g, " ");
}

function severityTone(sev?: string | null): string {
  const s = (sev || "").toLowerCase();
  if (s === "critical" || s === "high") return "pill-red";
  if (s === "medium") return "pill-amber";
  if (s === "low") return "pill-cobalt";
  return "pill-muted";
}

const ErrLine = ({ text }: { text?: string }) =>
  text ? (
    <div style={{ color: "var(--red)", fontSize: 12.5, marginTop: 8 }}>{text}</div>
  ) : null;

// ---- 1. VAULT --------------------------------------------------------------

function VaultSection() {
  const { vaultUnlocked, refreshVault } = useApp();
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  async function unlock(e: React.FormEvent) {
    e.preventDefault();
    if (!password) return;
    setBusy(true);
    setErr("");
    try {
      await api.post("/auth/vault/unlock", { password });
      setPassword("");
      await refreshVault();
    } catch (ex) {
      setErr(errMessage(ex, "Could not unlock the vault."));
    } finally {
      setBusy(false);
    }
  }

  async function lock() {
    setBusy(true);
    setErr("");
    try {
      await api.post("/auth/vault/lock");
      await refreshVault();
    } catch (ex) {
      setErr(errMessage(ex, "Could not lock the vault."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card" style={{ padding: 20 }}>
      <div className="between wrap" style={{ gap: 10, alignItems: "flex-start" }}>
        <div className="section-title" style={{ margin: 0 }}>Vault</div>
        <Pill tone={vaultUnlocked ? "pill-emerald" : "pill-amber"}>
          <span className="row" style={{ gap: 6 }}>
            <Icon name={vaultUnlocked ? "unlock" : "lock"} size={12} />
            {vaultUnlocked ? "unlocked" : "locked"}
          </span>
        </Pill>
      </div>
      <p className="muted" style={{ marginTop: 8, fontSize: 13.5, maxWidth: 720, lineHeight: 1.6 }}>
        The vault encrypts stored secrets — API keys and source credentials — at rest. It auto-locks after a
        period of inactivity so that idle sessions never leave decryption keys resident in memory. Unlock it to
        add or use provider keys; lock it when you step away.
      </p>

      {vaultUnlocked ? (
        <div className="row wrap" style={{ gap: 10, marginTop: 14, alignItems: "center" }}>
          <button className="btn btn-danger" onClick={lock} disabled={busy}>
            {busy ? "Locking…" : "Lock vault"}
          </button>
          <span className="dim" style={{ fontSize: 12.5 }}>
            Secrets stay encrypted at rest whether locked or unlocked; locking clears the in-memory key.
          </span>
        </div>
      ) : (
        <form onSubmit={unlock} className="row wrap" style={{ gap: 10, marginTop: 14, alignItems: "flex-end" }}>
          <label className="field" style={{ flex: 1, minWidth: 240 }}>
            <span className="lab">Account password</span>
            <input
              className="input"
              type="password"
              autoComplete="current-password"
              placeholder="Enter your password to unlock"
              value={password}
              onChange={(e: React.ChangeEvent<HTMLInputElement>) => setPassword(e.target.value)}
            />
          </label>
          <button className="btn btn-primary" type="submit" disabled={busy || !password}>
            {busy ? "Unlocking…" : "Unlock vault"}
          </button>
        </form>
      )}
      <ErrLine text={err} />
    </section>
  );
}

// ---- 2. AI PROVIDERS -------------------------------------------------------

function ProvidersSection() {
  const [data, setData] = useState<any | null>(null);
  const [kind, setKind] = useState("");
  const [name, setName] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [defaultModel, setDefaultModel] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [delErr, setDelErr] = useState("");

  const load = useCallback(async () => {
    try {
      const d = await api.get<any>("/providers");
      setData(d || { providers: [], kinds: [] });
      const kinds: string[] = Array.isArray(d?.kinds) ? d.kinds : [];
      setKind((cur: string) => cur || kinds[0] || "openai");
    } catch {
      setData({ providers: [], kinds: [] });
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function add(e: React.FormEvent) {
    e.preventDefault();
    if (!kind || !name.trim()) {
      setErr("A kind and a name are required.");
      return;
    }
    setBusy(true);
    setErr("");
    try {
      await api.post("/providers", {
        kind,
        name: name.trim(),
        base_url: baseUrl.trim() || undefined,
        default_model: defaultModel.trim() || undefined,
        api_key: apiKey.trim() || undefined,
      });
      setName("");
      setBaseUrl("");
      setDefaultModel("");
      setApiKey("");
      await load();
    } catch (ex) {
      setErr(errMessage(ex, "Could not add this provider."));
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: number) {
    setDelErr("");
    try {
      await api.del(`/providers/${id}`);
      await load();
    } catch (ex) {
      setDelErr(errMessage(ex, "Could not remove this provider."));
    }
  }

  if (data === null) return <SectionCard title="AI providers"><Loading label="Loading providers…" /></SectionCard>;

  const providers: any[] = Array.isArray(data.providers) ? data.providers : [];
  const kinds: string[] = Array.isArray(data.kinds) ? data.kinds : [];

  return (
    <section className="card" style={{ padding: 20 }}>
      <div className="section-title" style={{ margin: 0 }}>AI providers</div>
      <p className="muted" style={{ marginTop: 8, fontSize: 13.5, maxWidth: 720, lineHeight: 1.6 }}>
        Bring your own models. Add OpenAI-compatible, Anthropic, Gemini, OpenRouter, Ollama, or fully custom
        endpoints. API keys are stored encrypted and require an unlocked vault.
      </p>

      {providers.length === 0 ? (
        <div style={{ marginTop: 14 }}>
          <Empty title="No providers configured" hint="Add one below to enable model-backed analysis." />
        </div>
      ) : (
        <div className="grid" style={{ gap: 10, marginTop: 14 }}>
          {providers.map((p: any) => (
            <div key={p.id} className="card solid" style={{ padding: 14 }}>
              <div className="between wrap" style={{ gap: 10, alignItems: "flex-start" }}>
                <div style={{ minWidth: 0, flex: 1 }}>
                  <div className="row wrap" style={{ gap: 8, alignItems: "center" }}>
                    <span style={{ fontSize: 14.5, fontWeight: 560 }}>{p.name}</span>
                    <Pill tone="pill-cobalt">{p.kind}</Pill>
                    {p.has_key ? <Pill tone="pill-emerald">key stored</Pill> : <Pill tone="pill-muted">no key</Pill>}
                    {p.enabled === false && <Pill tone="pill-amber">disabled</Pill>}
                  </div>
                  <div className="dim mono" style={{ marginTop: 8, fontSize: 12, wordBreak: "break-word" }}>
                    {p.default_model ? <span>model: {p.default_model}</span> : <span>no default model</span>}
                    {p.base_url ? <span>{"  ·  "}{p.base_url}</span> : null}
                  </div>
                </div>
                <button className="btn btn-ghost btn-sm btn-danger" onClick={() => remove(p.id)}>
                  Remove
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
      <ErrLine text={delErr} />

      <div className="hr" style={{ margin: "18px 0" }} />

      <div className="eyebrow">Add a provider</div>
      <form onSubmit={add} className="grid" style={{ gap: 12, marginTop: 12 }}>
        <div className="grid g2" style={{ gap: 12 }}>
          <label className="field">
            <span className="lab">Kind</span>
            <select
              className="select"
              value={kind}
              onChange={(e: React.ChangeEvent<HTMLSelectElement>) => setKind(e.target.value)}
            >
              {kinds.map((k: string) => (
                <option key={k} value={k}>{k}</option>
              ))}
            </select>
          </label>
          <label className="field">
            <span className="lab">Name</span>
            <input
              className="input"
              placeholder="e.g. My OpenAI"
              value={name}
              onChange={(e: React.ChangeEvent<HTMLInputElement>) => setName(e.target.value)}
            />
          </label>
        </div>
        <div className="grid g2" style={{ gap: 12 }}>
          <label className="field">
            <span className="lab">Base URL (optional)</span>
            <input
              className="input"
              placeholder="https://api.example.com/v1"
              value={baseUrl}
              onChange={(e: React.ChangeEvent<HTMLInputElement>) => setBaseUrl(e.target.value)}
            />
          </label>
          <label className="field">
            <span className="lab">Default model (optional)</span>
            <input
              className="input"
              placeholder="e.g. gpt-4o-mini"
              value={defaultModel}
              onChange={(e: React.ChangeEvent<HTMLInputElement>) => setDefaultModel(e.target.value)}
            />
          </label>
        </div>
        <label className="field">
          <span className="lab">API key (optional · stored encrypted)</span>
          <input
            className="input"
            type="password"
            autoComplete="off"
            placeholder="Requires an unlocked vault"
            value={apiKey}
            onChange={(e: React.ChangeEvent<HTMLInputElement>) => setApiKey(e.target.value)}
          />
        </label>
        <div className="row between wrap" style={{ gap: 10 }}>
          {err ? <span style={{ color: "var(--red)", fontSize: 12.5 }}>{err}</span> : <span />}
          <button className="btn btn-primary" type="submit" disabled={busy || !name.trim()}>
            {busy ? "Adding…" : "Add provider"}
          </button>
        </div>
      </form>
    </section>
  );
}

// ---- 3. MODEL ROLES --------------------------------------------------------

function ModelRolesSection() {
  const [data, setData] = useState<any | null>(null);
  const [providers, setProviders] = useState<any[]>([]);
  const [edit, setEdit] = useState<Record<string, { provider_id: string; model: string }>>({});
  const [busyRole, setBusyRole] = useState<string | null>(null);
  const [rowErr, setRowErr] = useState<Record<string, string>>({});
  const [rowOk, setRowOk] = useState<Record<string, boolean>>({});

  const load = useCallback(async () => {
    try {
      const [roles, provs] = await Promise.all([
        api.get<any>("/model-roles"),
        api.get<any>("/providers").catch(() => null),
      ]);
      const assignments: Record<string, any> = roles?.assignments || {};
      const roleList: string[] = Array.isArray(roles?.roles) ? roles.roles : [];
      const next: Record<string, { provider_id: string; model: string }> = {};
      roleList.forEach((r: string) => {
        const a = assignments[r] || {};
        next[r] = {
          provider_id: a.provider_id != null ? String(a.provider_id) : "",
          model: a.model || "",
        };
      });
      setEdit(next);
      setProviders(Array.isArray(provs?.providers) ? provs.providers : []);
      setData({ roles: roleList });
    } catch {
      setData({ roles: [] });
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  function update(role: string, patch: Partial<{ provider_id: string; model: string }>) {
    setEdit((prev: Record<string, { provider_id: string; model: string }>) => ({
      ...prev,
      [role]: { ...prev[role], ...patch },
    }));
    setRowOk((prev: Record<string, boolean>) => ({ ...prev, [role]: false }));
  }

  async function save(role: string) {
    const cur = edit[role] || { provider_id: "", model: "" };
    setBusyRole(role);
    setRowErr((p: Record<string, string>) => ({ ...p, [role]: "" }));
    try {
      await api.post("/model-roles", {
        role,
        provider_id: cur.provider_id ? Number(cur.provider_id) : null,
        model: cur.model.trim() || null,
      });
      setRowOk((p: Record<string, boolean>) => ({ ...p, [role]: true }));
      await load();
    } catch (ex) {
      setRowErr((p: Record<string, string>) => ({ ...p, [role]: errMessage(ex, "Could not save this role.") }));
    } finally {
      setBusyRole(null);
    }
  }

  if (data === null) return <SectionCard title="Model roles"><Loading label="Loading roles…" /></SectionCard>;

  const roles: string[] = Array.isArray(data.roles) ? data.roles : [];

  return (
    <section className="card" style={{ padding: 20 }}>
      <div className="section-title" style={{ margin: 0 }}>Model roles</div>
      <p className="muted" style={{ marginTop: 8, fontSize: 13.5, maxWidth: 720, lineHeight: 1.6 }}>
        Different jobs want different models — a cheap fast model can classify a portfolio while a stronger one
        reviews patches. Assign a provider and model per role. Retrieval keeps the context small, so even large
        portfolios stay affordable.
      </p>

      {roles.length === 0 ? (
        <div style={{ marginTop: 14 }}>
          <Empty title="No roles available" hint="Roles are defined by the analysis engine." />
        </div>
      ) : (
        <div className="grid" style={{ gap: 10, marginTop: 14 }}>
          {roles.map((role: string) => {
            const cur = edit[role] || { provider_id: "", model: "" };
            const busy = busyRole === role;
            return (
              <div key={role} className="card solid" style={{ padding: 14 }}>
                <div className="row wrap" style={{ gap: 12, alignItems: "flex-end" }}>
                  <div style={{ minWidth: 160, flex: "0 0 auto" }}>
                    <div style={{ fontSize: 13.5, fontWeight: 560 }}>{humanize(role)}</div>
                  </div>
                  <label className="field" style={{ flex: 1, minWidth: 180, marginBottom: 0 }}>
                    <span className="lab">Provider</span>
                    <select
                      className="select"
                      value={cur.provider_id}
                      onChange={(e: React.ChangeEvent<HTMLSelectElement>) => update(role, { provider_id: e.target.value })}
                    >
                      <option value="">— unassigned —</option>
                      {providers.map((p: any) => (
                        <option key={p.id} value={String(p.id)}>
                          {p.name} ({p.kind})
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="field" style={{ flex: 1, minWidth: 160, marginBottom: 0 }}>
                    <span className="lab">Model</span>
                    <input
                      className="input"
                      placeholder="provider default"
                      value={cur.model}
                      onChange={(e: React.ChangeEvent<HTMLInputElement>) => update(role, { model: e.target.value })}
                    />
                  </label>
                  <button className="btn btn-sm" onClick={() => save(role)} disabled={busy}>
                    {busy ? "Saving…" : rowOk[role] ? "Saved" : "Save"}
                  </button>
                </div>
                <ErrLine text={rowErr[role]} />
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}

// ---- 4. MODEL RUNS (audit) -------------------------------------------------

function ModelRunsSection() {
  const [data, setData] = useState<any | null>(null);

  useEffect(() => {
    api
      .get<any>("/model-runs")
      .then((d: any) => setData(d || { runs: [], total_cost_usd: 0, total_tokens: 0 }))
      .catch(() => setData({ runs: [], total_cost_usd: 0, total_tokens: 0 }));
  }, []);

  if (data === null) return <SectionCard title="Model runs"><Loading label="Loading model runs…" /></SectionCard>;

  const runs: any[] = Array.isArray(data.runs) ? data.runs : [];

  return (
    <section className="card" style={{ padding: 20 }}>
      <div className="section-title" style={{ margin: 0 }}>Model runs</div>
      <p className="muted" style={{ marginTop: 8, fontSize: 13.5, maxWidth: 720, lineHeight: 1.6 }}>
        Every model call is metered. Model output is always distinguishable from programmatic evidence — nothing
        the model says is silently promoted to fact.
      </p>

      <div className="grid g2" style={{ gap: 12, marginTop: 14 }}>
        <Stat label="Estimated cost" value={`$${Number(data.total_cost_usd || 0).toFixed(4)}`} />
        <Stat label="Total tokens" value={Number(data.total_tokens || 0).toLocaleString()} />
      </div>

      {runs.length === 0 ? (
        <div style={{ marginTop: 14 }}>
          <Empty title="No model runs yet" hint="Runs appear here once analysis uses a configured provider." />
        </div>
      ) : (
        <div style={{ marginTop: 14, overflowX: "auto" }}>
          <table className="tbl">
            <thead>
              <tr>
                <th>Role</th>
                <th>Model</th>
                <th>Tokens</th>
                <th>Cost</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((r: any) => {
                const tokens = Number(r.prompt_tokens || 0) + Number(r.completion_tokens || 0);
                return (
                  <tr key={r.id}>
                    <td>{humanize(r.role || "")}</td>
                    <td className="mono" style={{ fontSize: 12.5 }}>
                      {r.model || "—"}
                      {r.provider_kind ? <span className="dim">{"  ·  "}{r.provider_kind}</span> : null}
                    </td>
                    <td className="mono">{tokens.toLocaleString()}</td>
                    <td className="mono">${Number(r.cost_estimate_usd || 0).toFixed(4)}</td>
                    <td>
                      {r.error ? (
                        <Pill tone="pill-red">error</Pill>
                      ) : (
                        <Pill tone="pill-emerald">ok</Pill>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

// ---- 5. SCORING WEIGHTS ----------------------------------------------------

function WeightsSection() {
  const [defaults, setDefaults] = useState<Record<string, number>>({});
  const [weights, setWeights] = useState<Record<string, number> | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [note, setNote] = useState("");

  const load = useCallback(async () => {
    try {
      const d = await api.get<any>("/settings");
      const w: Record<string, number> = d?.scoring_weights || {};
      const def: Record<string, number> = d?.default_weights || {};
      setDefaults(def);
      setWeights({ ...def, ...w });
    } catch {
      setWeights({});
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  function setWeight(key: string, value: number) {
    setWeights((prev: Record<string, number> | null) => ({ ...(prev || {}), [key]: value }));
    setNote("");
  }

  async function save() {
    if (!weights) return;
    setBusy(true);
    setErr("");
    setNote("");
    try {
      const res = await api.post<any>("/settings/weights", { weights });
      setNote(res?.note || "Weights saved. Re-analyze repositories to apply.");
      if (res?.weights) setWeights(res.weights);
    } catch (ex) {
      setErr(errMessage(ex, "Could not save weights."));
    } finally {
      setBusy(false);
    }
  }

  function reset() {
    setWeights({ ...defaults });
    setNote("Reset to defaults — click Save to apply.");
  }

  if (weights === null) return <SectionCard title="Scoring weights"><Loading label="Loading weights…" /></SectionCard>;

  const keys = Object.keys(weights);

  return (
    <section className="card" style={{ padding: 20 }}>
      <div className="section-title" style={{ margin: 0 }}>Scoring weights</div>
      <p className="muted" style={{ marginTop: 8, fontSize: 13.5, maxWidth: 720, lineHeight: 1.6 }}>
        The ship score is a weighted blend of readiness dimensions. Tune the weights to match what completion
        means for you — then re-analyze repositories so the new weights take effect.
      </p>

      {keys.length === 0 ? (
        <div style={{ marginTop: 14 }}>
          <Empty title="No weights available" hint="Scoring weights are defined by the engine." />
        </div>
      ) : (
        <div className="grid g2" style={{ gap: 12, marginTop: 14 }}>
          {keys.map((k: string) => (
            <label key={k} className="field" style={{ marginBottom: 0 }}>
              <span className="lab">{humanize(k)}</span>
              <div className="row" style={{ gap: 10, alignItems: "center" }}>
                <input
                  type="range"
                  min={0}
                  max={0.4}
                  step={0.01}
                  value={weights[k]}
                  onChange={(e: React.ChangeEvent<HTMLInputElement>) => setWeight(k, Number(e.target.value))}
                  style={{ flex: 1 }}
                />
                <input
                  className="input mono"
                  type="number"
                  min={0}
                  step={0.01}
                  value={weights[k]}
                  onChange={(e: React.ChangeEvent<HTMLInputElement>) => setWeight(k, Number(e.target.value))}
                  style={{ width: 84 }}
                />
              </div>
            </label>
          ))}
        </div>
      )}

      {note && <div style={{ color: "var(--emerald)", fontSize: 12.5, marginTop: 12 }}>{note}</div>}
      <ErrLine text={err} />

      <div className="row wrap" style={{ gap: 10, marginTop: 14 }}>
        <button className="btn btn-primary" onClick={save} disabled={busy}>
          {busy ? "Saving…" : "Save weights"}
        </button>
        <button className="btn btn-ghost" onClick={reset} disabled={busy}>
          Reset to defaults
        </button>
      </div>
    </section>
  );
}

// ---- 6. SECURITY -----------------------------------------------------------

function SecuritySection() {
  const [data, setData] = useState<any | null>(null);

  useEffect(() => {
    api
      .get<any>("/security/overview")
      .then((d: any) => setData(d || {}))
      .catch(() => setData({}));
  }, []);

  if (data === null) return <SectionCard title="Security"><Loading label="Loading security overview…" /></SectionCard>;

  const exposed = Number(data.exposed_credential_findings || 0);

  return (
    <section className="card" style={{ padding: 20 }}>
      <div className="section-title" style={{ margin: 0 }}>Security</div>
      <p className="muted" style={{ marginTop: 8, fontSize: 13.5, maxWidth: 720, lineHeight: 1.6 }}>
        CLOSEOUT is self-hosted and private by default. It talks to GitHub read-only unless you explicitly
        approve a write, and it never phones home.
      </p>

      <div className="grid" style={{ gap: 0, marginTop: 14 }}>
        <div className="list-row">
          <span style={{ flex: 1 }}>Vault</span>
          <Pill tone={data.vault_unlocked ? "pill-emerald" : "pill-amber"}>
            {data.vault_unlocked ? "unlocked" : "locked"}
          </Pill>
        </div>
        <div className="list-row">
          <span style={{ flex: 1 }}>GitHub access default</span>
          <Pill tone={data.read_only_github_default ? "pill-emerald" : "pill-amber"}>
            {data.read_only_github_default ? "read-only" : "read-write"}
          </Pill>
        </div>
        <div className="list-row">
          <span style={{ flex: 1 }}>Telemetry</span>
          <Pill tone="pill-emerald">{data.telemetry_enabled ? "enabled" : "disabled"}</Pill>
        </div>
        <div className="list-row">
          <span style={{ flex: 1 }}>Exposed credential findings</span>
          <Pill tone={exposed > 0 ? "pill-red" : "pill-emerald"}>{exposed}</Pill>
        </div>
        <div className="list-row">
          <span style={{ flex: 1 }}>Repositories scanned</span>
          <span className="mono">{Number(data.repos_scanned || 0)}</span>
        </div>
        <div className="list-row">
          <span style={{ flex: 1, minWidth: 0 }}>Encryption</span>
          <span className="dim" style={{ fontSize: 12.5, textAlign: "right", maxWidth: 420 }}>
            {data.encryption || "—"}
          </span>
        </div>
      </div>
    </section>
  );
}

// ---- 7. BACKUP / RESTORE ---------------------------------------------------

function BackupRestoreSection() {
  const [exportPass, setExportPass] = useState("");
  const [exportBusy, setExportBusy] = useState(false);
  const [exportErr, setExportErr] = useState("");
  const [exportOk, setExportOk] = useState("");

  const [restorePass, setRestorePass] = useState("");
  const [restoreFile, setRestoreFile] = useState<File | null>(null);
  const [restoreBusy, setRestoreBusy] = useState(false);
  const [restoreErr, setRestoreErr] = useState("");
  const [restored, setRestored] = useState<Record<string, any> | null>(null);

  async function doExport(e: React.FormEvent) {
    e.preventDefault();
    if (exportPass.length < 8) {
      setExportErr("Passphrase must be at least 8 characters.");
      return;
    }
    setExportBusy(true);
    setExportErr("");
    setExportOk("");
    try {
      const fd = new FormData();
      fd.append("passphrase", exportPass);
      const blob = await api.postForm<Blob>("/backup", fd);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "closeout-backup.json.enc";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setExportOk("Encrypted backup downloaded.");
      setExportPass("");
    } catch (ex) {
      setExportErr(errMessage(ex, "Could not export a backup."));
    } finally {
      setExportBusy(false);
    }
  }

  async function doRestore(e: React.FormEvent) {
    e.preventDefault();
    if (!restoreFile) {
      setRestoreErr("Choose a backup file to restore.");
      return;
    }
    if (restorePass.length < 8) {
      setRestoreErr("Passphrase must be at least 8 characters.");
      return;
    }
    setRestoreBusy(true);
    setRestoreErr("");
    setRestored(null);
    try {
      const fd = new FormData();
      fd.append("passphrase", restorePass);
      fd.append("file", restoreFile);
      const res = await api.postForm<any>("/restore", fd);
      setRestored(res?.restored || {});
      setRestorePass("");
      setRestoreFile(null);
    } catch (ex) {
      setRestoreErr(errMessage(ex, "Could not restore this backup."));
    } finally {
      setRestoreBusy(false);
    }
  }

  return (
    <section className="card" style={{ padding: 20 }}>
      <div className="section-title" style={{ margin: 0 }}>Backup &amp; restore</div>
      <p className="muted" style={{ marginTop: 8, fontSize: 13.5, maxWidth: 720, lineHeight: 1.6 }}>
        Export an encrypted snapshot of your workspace, or restore from one. Backups are encrypted with a
        passphrase you choose — keep it safe, it is the only way to open the file.
      </p>

      <div className="grid g2" style={{ gap: 16, marginTop: 14 }}>
        {/* Export */}
        <div className="card solid" style={{ padding: 16 }}>
          <div className="eyebrow" style={{ color: "var(--cobalt)" }}>Export</div>
          <form onSubmit={doExport} className="grid" style={{ gap: 12, marginTop: 12 }}>
            <label className="field" style={{ marginBottom: 0 }}>
              <span className="lab">Passphrase (min 8 characters)</span>
              <input
                className="input"
                type="password"
                autoComplete="off"
                placeholder="Encrypts the backup file"
                value={exportPass}
                onChange={(e: React.ChangeEvent<HTMLInputElement>) => setExportPass(e.target.value)}
              />
            </label>
            <button className="btn btn-primary" type="submit" disabled={exportBusy}>
              {exportBusy ? "Exporting…" : "Export encrypted backup"}
            </button>
          </form>
          {exportOk && <div style={{ color: "var(--emerald)", fontSize: 12.5, marginTop: 10 }}>{exportOk}</div>}
          <ErrLine text={exportErr} />
        </div>

        {/* Restore */}
        <div className="card solid" style={{ padding: 16 }}>
          <div className="eyebrow" style={{ color: "var(--amber)" }}>Restore</div>
          <form onSubmit={doRestore} className="grid" style={{ gap: 12, marginTop: 12 }}>
            <label className="field" style={{ marginBottom: 0 }}>
              <span className="lab">Passphrase</span>
              <input
                className="input"
                type="password"
                autoComplete="off"
                placeholder="The passphrase the backup was made with"
                value={restorePass}
                onChange={(e: React.ChangeEvent<HTMLInputElement>) => setRestorePass(e.target.value)}
              />
            </label>
            <label className="field" style={{ marginBottom: 0 }}>
              <span className="lab">Backup file</span>
              <input
                className="input"
                type="file"
                onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                  setRestoreFile(e.target.files && e.target.files[0] ? e.target.files[0] : null)
                }
              />
            </label>
            <button className="btn btn-primary" type="submit" disabled={restoreBusy}>
              {restoreBusy ? "Restoring…" : "Restore from backup"}
            </button>
          </form>
          <ErrLine text={restoreErr} />
          {restored && (
            <div style={{ marginTop: 12 }}>
              <div className="eyebrow" style={{ color: "var(--emerald)" }}>Restored</div>
              <div className="row wrap" style={{ gap: 8, marginTop: 8 }}>
                {Object.entries(restored).map(([k, v]: [string, any]) => (
                  <Pill key={k} tone="pill-emerald">
                    {humanize(k)}: {String(v)}
                  </Pill>
                ))}
                {Object.keys(restored).length === 0 && (
                  <span className="dim" style={{ fontSize: 12.5 }}>Nothing to restore from this file.</span>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}

// ---- 8. AUDIT LOG ----------------------------------------------------------

function AuditSection() {
  const [data, setData] = useState<any | null>(null);

  useEffect(() => {
    api
      .get<any>("/audit")
      .then((d: any) => setData(d || { events: [] }))
      .catch(() => setData({ events: [] }));
  }, []);

  if (data === null) return <SectionCard title="Audit log"><Loading label="Loading audit log…" /></SectionCard>;

  const events: any[] = Array.isArray(data.events) ? data.events : [];

  return (
    <section className="card" style={{ padding: 20 }}>
      <div className="section-title" style={{ margin: 0 }}>Audit log</div>
      <p className="muted" style={{ marginTop: 8, fontSize: 13.5, maxWidth: 720, lineHeight: 1.6 }}>
        A local, append-only record of sensitive actions — vault access, credential changes, backups, and writes.
      </p>

      {events.length === 0 ? (
        <div style={{ marginTop: 14 }}>
          <Empty title="No audit events" hint="Sensitive actions are recorded here as they happen." />
        </div>
      ) : (
        <div style={{ marginTop: 14, overflowX: "auto" }}>
          <table className="tbl">
            <thead>
              <tr>
                <th>Action</th>
                <th>Severity</th>
                <th>When</th>
              </tr>
            </thead>
            <tbody>
              {events.map((ev: any) => (
                <tr key={ev.id}>
                  <td className="mono" style={{ fontSize: 12.5 }}>
                    {ev.action}
                    {ev.subject_type ? <span className="dim">{"  ·  "}{ev.subject_type}</span> : null}
                  </td>
                  <td>
                    {ev.severity ? (
                      <Pill tone={severityTone(ev.severity)}>{ev.severity}</Pill>
                    ) : (
                      <Pill tone="pill-muted">info</Pill>
                    )}
                  </td>
                  <td className="dim" style={{ fontSize: 12.5, whiteSpace: "nowrap" }}>{fmtWhen(ev.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

// ---- shared loading-state card wrapper -------------------------------------

function SectionCard({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="card" style={{ padding: 20 }}>
      <div className="section-title" style={{ margin: 0 }}>{title}</div>
      <div style={{ marginTop: 8 }}>{children}</div>
    </section>
  );
}

// ---- page ------------------------------------------------------------------

export default function SettingsPage() {
  return (
    <div className="grid" style={{ gap: 20 }}>
      <div className="between wrap" style={{ gap: 12, alignItems: "flex-end" }}>
        <div>
          <div className="eyebrow row" style={{ gap: 8, color: "var(--cobalt)" }}>
            <Icon name="settings" size={16} /> Configuration
          </div>
          <h1 className="h-hero" style={{ marginTop: 6 }}>Settings</h1>
        </div>
      </div>

      <VaultSection />
      <ProvidersSection />
      <ModelRolesSection />
      <ModelRunsSection />
      <WeightsSection />
      <SecuritySection />
      <BackupRestoreSection />
      <AuditSection />
    </div>
  );
}
