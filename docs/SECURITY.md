# CLOSEOUT — Security

CLOSEOUT is local-first and treats your repositories and credentials as
sensitive by default.

## Authentication & sessions

- **Local owner account**, created on first run. No cloud account is required.
- Passwords hashed with **Argon2id** (`argon2-cffi`), automatically re-hashed on
  login when parameters change. Optional passkey (WebAuthn) storage is modeled.
- Sessions are carried in a **signed, timed cookie** (`itsdangerous`), `HttpOnly`,
  `SameSite=Lax`, and `Secure` when `CLOSEOUT_COOKIE_SECURE=true` (HTTPS).

## The credential vault

- GitHub tokens and AI provider keys are **encrypted at rest** with Fernet
  (AES-128-CBC + HMAC), using a key derived from `CLOSEOUT_SECRET_KEY`.
- The vault **auto-locks after idle timeout** (`CLOSEOUT_VAULT_IDLE_TIMEOUT_SECONDS`,
  default 30 min). Storing a credential, scanning GitHub, approving a write job,
  or using an AI provider requires an unlocked vault.
- Secrets are **never** returned to the browser and **never** stored in browser
  local storage. Only non-reversible fingerprints are surfaced.

## Web hardening

- **CSRF**: signed double-submit token (`X-CSRF-Token` header must match the
  `closeout_csrf` cookie) on all mutating `/api` requests.
- **Rate limiting**: per-IP token bucket, stricter on `/api/auth`.
- **Strict CSP** and security headers (`X-Content-Type-Options`, `X-Frame-Options:
  DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy`) on both the API and
  the web app; HSTS when served over HTTPS.
- Input validation via Pydantic on every endpoint.

## GitHub access

- **Read-only by default.** Connections are created with read-only scope.
- Every write (branch, commit, push, PR) is a **Build Room job that requires
  explicit approval**. Deliveries always target a fresh `closeout/*` branch,
  never a protected or default branch, and **never force-push**.

## Sandboxed execution

- Repository code is **never executed on the host**. Commands run inside a
  disposable Docker container against a throwaway copy of the repo.
- Enforced limits: CPU, memory, PID count, wall-time, and output size.
- **Outbound network is disabled by default**; it can be enabled per job with
  explicit approval.
- Only a minimal explicit environment is passed — the host environment and one
  repository's credentials are never exposed to another job.
- Full job logs are preserved; every file change is a reviewable diff.

`analyze` mode is host-safe static analysis (reads files, runs CLOSEOUT's own
engines) and does not execute repository code, so it works without Docker.

## Secret & dependency scanning

- The analysis engine flags likely committed secrets (private keys, AWS/Google/
  Slack tokens, API-key assignments, committed `.env` with values) and surfaces
  them as security blockers and portfolio risk.
- Secrets are redacted from job logs and delivery commands.

## Audit, backup, privacy

- Sensitive actions (login, connect, scan, approve, deliver, backup) are recorded
  in `audit_events` and every model call in `model_runs`.
- **Encrypted backup/restore**: durable, user-authored data is exported as a
  passphrase-encrypted file (scrypt-derived Fernet key). Provider keys are *not*
  exported — they stay in the vault.
- **No analytics or telemetry** are enabled, ever.

## Operational recommendations

- Set a strong `CLOSEOUT_SECRET_KEY` and keep it secret; rotating it invalidates
  the vault (secrets must be re-entered) and existing sessions.
- Serve over HTTPS (reverse proxy) and set `CLOSEOUT_COOKIE_SECURE=true`.
- If you do not use the sandbox, omit the Docker socket mount in
  `docker-compose.yml` — it grants the worker control of the host Docker daemon.
