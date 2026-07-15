# Using CLOSEOUT from Android / Termux

CLOSEOUT is a responsive PWA that works well on Android phones (including the
Galaxy S24 Ultra) and tablets in desktop mode. The usual setup is:

> **Run the server on a VPS or a machine on your network, and use the phone as a
> client** (browser or installed PWA). CLOSEOUT is not intended to run its full
> Docker stack on the phone itself.

## A. Use your phone as a client (recommended)

1. Deploy CLOSEOUT on a VPS (see `docs/DEPLOY_VPS.md`) or run `./scripts/dev.sh`
   on a machine on your LAN.
2. On the phone, open the URL (e.g. `https://closeout.example.com` or
   `http://<lan-ip>:3000`) in Chrome.
3. Use the browser menu → **Install app / Add to Home screen**. CLOSEOUT installs
   as a standalone PWA with its own icon, offline app shell, and bottom
   navigation tuned for phones.

Everything in the core workflow — onboarding, scanning, dossiers, families,
Build Room, Decision Ledger, Prompt Forge, Release Center — is usable from the
phone layout.

## B. Reach a home server from your phone via Termux (SSH tunnel)

If the server is on your home network and you are out, forward the port over SSH:

```bash
pkg update && pkg install openssh
# forward local 3000 on the phone to the server's 3000
ssh -N -L 3000:localhost:3000 user@your-server
```

Then open `http://localhost:3000` in the phone browser.

## C. Run only the API client tooling in Termux (advanced)

You can drive the API directly from Termux for scripting:

```bash
pkg install python git
# talk to a running CLOSEOUT API
curl -s https://closeout.example.com/api/health
```

## Notes

- Install `CLOSEOUT_COOKIE_SECURE=true` and serve over HTTPS so the PWA and
  cookies behave correctly on mobile.
- The service worker caches the app shell, so the UI opens instantly and degrades
  gracefully when the connection drops (API calls still require connectivity).
- On tablets in desktop mode, the sidebar navigation and keyboard shortcuts
  (⌘/Ctrl-K command palette) are available.
