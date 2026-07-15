# Deploying CLOSEOUT on a small Linux VPS

CLOSEOUT runs comfortably on a 1–2 vCPU / 2 GB RAM VPS. These steps assume
Ubuntu/Debian.

## 1. Install Docker

```bash
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker "$USER"   # log out/in for group to apply
```

## 2. Get the code and configure

```bash
git clone https://github.com/<you>/closeout.git
cd closeout
cp .env.example .env
```

Edit `.env`:

```ini
CLOSEOUT_SECRET_KEY=<openssl rand -base64 48>
POSTGRES_PASSWORD=<a strong password>
CLOSEOUT_COOKIE_SECURE=true
CLOSEOUT_ALLOWED_ORIGINS=https://closeout.example.com
```

## 3. Start

```bash
docker compose up --build -d
docker compose logs -f web worker
```

The web app listens on port 3000 (change with `CLOSEOUT_WEB_PORT`).

## 4. HTTPS reverse proxy (Caddy example)

`/etc/caddy/Caddyfile`:

```
closeout.example.com {
    reverse_proxy localhost:3000
}
```

```bash
sudo apt install caddy
sudo systemctl reload caddy
```

Caddy obtains and renews TLS automatically. With `CLOSEOUT_COOKIE_SECURE=true`,
cookies are marked Secure and HSTS is enabled.

## 5. Resource notes

- **Sandbox**: leave the `/var/run/docker.sock` mount in `docker-compose.yml` to
  enable sandboxed job execution. Remove it if you do not need it (see
  `docs/SECURITY.md`). Sandbox jobs are capped at 1 CPU / 1 GB / 15 min by
  default (`CLOSEOUT_SANDBOX_*`).
- **Postgres** persists in the `db-data` volume; app data (cloned repos, uploads,
  backups) in `worker-data`.
- **SQLite mode** (even smaller footprint, single user): set
  `CLOSEOUT_DATABASE_URL=sqlite:////data/closeout.db` on the worker and drop the
  `db` service.

## 6. Updating

```bash
git pull
docker compose up --build -d
```

Migrations run automatically on worker start (`alembic upgrade head`).

## 7. Backups

Take an in-app **encrypted backup** (Settings → Backup) for your decisions,
providers, and settings. For a full-state backup, snapshot the Docker volumes:

```bash
docker run --rm -v closeout_db-data:/v -v "$PWD":/b alpine \
  tar czf /b/db-backup.tgz -C /v .
docker run --rm -v closeout_worker-data:/v -v "$PWD":/b alpine \
  tar czf /b/worker-backup.tgz -C /v .
```

See `docs/BACKUP_RESTORE.md`.
