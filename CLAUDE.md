# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Shaunzen (shaunzen.com, GitHub Pages) is a launcher: one `index.html` with Work / Life / Systems tiles linking to Shaun's services. No build system, no framework, no npm. The old standalone tools (trackers, notes, references, books) were removed in Nov 2026 — don't recreate them. `books.html` and `training.html` are the exceptions: read-only views of private data (book register, Garmin sync), not editing tools.

The repo is PUBLIC. Never commit personal data, tokens, or private notes. Services that need privacy live on their own subdomain behind Cloudflare Access (`home.`, `energy.`, `terminal.`).

## Development

Open files directly in a browser, or serve locally with:
```
python3 -m http.server 8080
```

There are no tests, no linting tools, no CI. Correctness is verified by opening the page in a browser.

## Adding a link

Copy a `tool-card` line in `index.html` into the right section (Work / Life / Homelab / Systems). Add `<span class="lock">locked</span>` inside `.card-meta` if the target sits behind Cloudflare Access, or `<span class="tailnet">tailnet</span>` if it only opens over Tailscale. New local pages also go in the `ASSETS` list in `sw.js` (bump `CACHE`).

## Theme & design system

Every page uses the same CSS variables and fonts. Do not deviate.

**One exception: `finance.html`** has its own fintech-style look (system sans-serif, dark by default with a light toggle, card layout), at Shaun's request in Nov 2026. It still keeps the home button and breadcrumb. Its chart colours are validated for colour-blind safety in both themes. Don't apply that look to other pages, and don't pull finance.html back to the site theme.

**Fonts (Google Fonts):**
- `'New Rocker', cursive` — headings (`h1`) only
- `'Spectral', serif` — body text
- `'IBM Plex Mono', monospace` — labels, data, monospace UI

**Font link (copy exactly):**
```html
<link href="https://fonts.googleapis.com/css2?family=New+Rocker&family=Spectral:ital,wght@0,300;0,400;1,300;1,400&family=IBM+Plex+Mono:wght@300;400&display=swap" rel="stylesheet">
```

**CSS variables (canonical set — copy into every `:root`):**
```css
:root {
  --bg:#f0f4f5; --surface:#e4ecee; --surface2:#dde7ea;
  --border:#c0ced2; --slate:#bfcbce;
  --ink:#1a2628; --muted:#4a6068; --faint:#8fa0a5;
  --accent:#2a5a6a; --accent-light:#3a7a8c; --accent-faint:#e0ecf0;
  --warm:#c45e2a; --gold:#8a6a20; --green:#3a6a2a; --red:#7a2020; --purple:#5a3a7a;
  --cream:#f0f4f5; --parchment:#e4ecee; --teal:#2a5a6a; --teal-light:#3a7a8c; --teal-faint:#e0ecf0;
  --burnt:#c45e2a; --burnt-faint:#f5ede8;
}
```

`--cream`, `--parchment`, `--teal`, `--burnt` are legacy aliases for old pages — keep them so existing CSS doesn't break.

## Page template

Every sub-page must include these three structural elements:

```html
<!-- 1. Fixed home button (top-left, always visible) -->
<a class="home-btn" href="index.html">← Home</a>

<!-- 2. Header -->
<div class="header">
  <div class="header-label">Category label</div>
  <h1>Tool Name</h1>  <!-- New Rocker font -->
  <div class="header-sub">Short description</div>
</div>

<!-- 3. Breadcrumb footer (inside </body>, after </main>) -->
<div style="background:var(--surface);border-top:1px solid var(--border);padding:0.75rem 1.5rem;font-family:'IBM Plex Mono',monospace;font-size:10px;letter-spacing:0.08em;color:var(--faint);text-align:center;">
  <a href="index.html" style="color:var(--accent);text-decoration:none;">Home</a> &rsaquo; Tool Name
</div>
```

Standard home-btn CSS:
```css
.home-btn { position:fixed; top:1rem; left:1rem; z-index:100; background:var(--accent); color:white; text-decoration:none; font-family:'IBM Plex Mono',monospace; font-size:10px; letter-spacing:0.15em; text-transform:uppercase; padding:0.5rem 0.9rem; border-radius:2px; transition:background 0.2s; }
.home-btn:hover { background:var(--accent-light); }
```

## Subdomains

| Host | What | How |
|------|------|-----|
| `shaunzen.com` | This launcher | GitHub Pages, Cloudflare DNS |
| `home.shaunzen.com` | Home Assistant | Cloudflared add-on on the HA box (tunnel `homeassistant`, it rewrites the DNS record on start). No Access: the companion app can't pass it, so HA's own login protects it. Browser Integrity Check is off for this host (config rule) because it blocked the (then EC2) energy scripts. Reverse-proxy settings (X-Forwarded-For, trusted proxies `172.30.32.0/23`, `fd0c:ac1e:2100::/48`) live in HA's UI since 2026.11, not `configuration.yaml` |
| `energy.shaunzen.com` | Energy dashboard | Cloudflare Access |
| `terminal.shaunzen.com` | Web terminal on the home server (`homelab`) | ttyd on 127.0.0.1:7681 → Cloudflare Tunnel → Cloudflare Access. ttyd rejects requests without `Cf-Access-Authenticated-User-Email` |
| `drive.shaunzen.com` | Web view of Shaun's homelab drive (`/tank/drive`) | File Browser Quantum on the home server (port 8085) → Cloudflare Tunnel → Cloudflare Access. The app has its own login too, since the drive holds personal paperwork |
| `api.shaunzen.com` | Live data for the launcher | Worker `shaunzen-api` (`workers/api/worker.js`), KV `shaunzen-api-state`, behind Access (plus JWT check in the worker). `/agent/*` is an Access bypass authenticated by the `AGENT_SECRET` bearer |

## Home server

Everything that used to run on AWS EC2 (`claude-code-server`, Sydney) moved on 2026-12-12 to a ThinkCentre at home running Ubuntu Server, Tailscale hostname `homelab`, user `shaun`. AWS is being shut down: don't add new AWS dependencies or links. Failed jobs alert Shaun through systemd `OnFailure=ntfy-unit-failed@%n.service` (ntfy topic `homelab-alerts` and his Telegram bot).

- The launcher's **Homelab** section links to its apps as `http://homelab:<port>` (Immich 2283, Jellyfin 8096, Paperless 8000, Forgejo 3000, Sonarr 8989, Radarr 7878, Prowlarr 9696, Bazarr 6767, Calibre-Web 8083, ntfy 8090, Scrutiny 8080; Homepage dashboard on 80). They only open on a device with Tailscale on and MagicDNS enabled. The repo is public, so only hostnames and ports go here: never Tailscale IPs, auth keys, API keys or passwords.
- Services that need to be reachable off the tailnet (`terminal.`, `api.` callers) go through Cloudflare Tunnel + Access from the home server, as before.
- `server/install-agent.sh`, `server/finance/setup.sh` and `server/finance/systemd/` use the homelab layout (`/home/shaun`, run with sudo).

## Live data (signed-in only)

The launcher is static and public. Everything live comes from `api.shaunzen.com` via `fetch(..., {credentials:'include'})`; signed-out visitors just see the sign-in link.

- `GET /summary` — status dots, tile details, mini HA dash, current book (from the book register; Hardcover only as a fallback), inbox count. Cached 60s in KV.
- `GET /books` — data for `books.html`: now reading (Kindle %), Claude's weekly picks, stats, recently finished, up next. Built from `books.json`, `reading-log.json` and `recommendations.md` in the private `sh4unn/book-register` repo (read with `GITHUB_TOKEN`), cached 5 min in KV. The register updates when Shaun plugs in the Kindle (weekly) and pushes to GitHub; the picks update every Monday.
- `GET /training` — data for `training.html`: `training.json` from the private `sh4unn/garmin-training` repo (var `TRAINING_REPO`), passed through as-is and cached 10 min in KV. A nightly GitHub Action there pulls Garmin Connect (activities, resting HR, HRV, sleep; no GPS). The page does all the analysis (gaps, missing session types, fitness/fatigue, build-back ramp). `training.html?demo` renders made-up data. `GITHUB_TOKEN` needs read-only Contents on that repo too.
- `/finance/*` — data for `finance.html` (Vanguard Super, Vanguard Personal Investor, Macquarie). `GET /finance/summary` returns monthly totals only (balances, contributions, growth inputs, spending by category, budgets, merchants to review, upload log); no transactions or account numbers ever reach the worker in plain text. `POST /finance/upload?type=…` takes an export the page has already encrypted in the browser with the server's RSA public key (`GET /finance/pubkey`; envelope `SZF1`, see the comment in `worker.js`), stored as `fin:up:<id>` for at most 14 days. `POST /finance/budgets` and `POST /finance/categories` queue the page's edits. `finance.html?demo` renders made-up numbers.
- The launcher's Finance dot comes from `fin:feed`, the Redbark feed health the server puts in its summary (`server/finance/fin/health.py`); `/summary` returns it as `status.finance` and `finance`.
- `/agent/finance/*` — the home server's side of the above, authenticated with its own `FINANCE_SECRET` bearer (not `AGENT_SECRET`): `GET inbox` (queued uploads, budgets, confirmed categories, typed balances and category moves in one read), `GET upload/<id>`, `POST done`, `POST categories-ack`, `POST balances-ack`, `POST adjustments-ack`, `PUT summary`, `PUT pubkey`. The server decrypts, parses and keeps raw files and the database on its own disk; only the summary comes back. Macquarie doesn't go through uploads any more: the server pulls it from Redbark open banking every 6 hours (`server/finance/fin/redbark.py`, key in `~/finance/.secrets/redbark_token` on the server).
- `POST /inbox` — capture box. Origin must be `https://shaunzen.com`. Body is plain text.
- `/agent/heartbeat`, `/agent/inbox`, `/agent/ack` — called every minute by `shaunzen-agent` on the home server (`server/install-agent.sh`). It writes captured notes to `~/inbox.md` of the server user.
- `/agent/shifts` — Teams Shifts as a subscribable calendar. A work Power Automate flow (hourly) POSTs the "List all shifts" output with `Authorization: Bearer <SHIFTS_PUSH_TOKEN>`; calendar apps subscribe to `/agent/shifts/<SHIFTS_FEED_TOKEN>.ics` (`.json` gives current/next shift for HA). One KV key `shifts`, written only on change. Secrets `SHIFTS_PUSH_TOKEN`, `SHIFTS_FEED_TOKEN`; vars `SHIFTS_USER_ID` (keeps just Shaun's shifts) and `SHIFTS_LOCATION` (address or "lat, long"), both dashboard only. Times are Brisbane local (AEST, no DST); unnamed shifts are titled "Work"; identical shifts (same start, end, name) show once.
- Mini HA dash entities live in the `DASH` array in `workers/api/worker.js`. Look up IDs in `~/GitHub/HomeAssistant/entities/register.md`.
- Optional worker secrets, set in the Cloudflare dashboard (never commit them): `HA_TOKEN` (HA long-lived token), `GITHUB_TOKEN` (fine-grained PAT, read-only Contents on `sh4unn/book-register`), `HARDCOVER_TOKEN` (legacy fallback). Optional var `BOOKS_REPO` overrides the repo.
- Deploying the worker: push to `main`. Cloudflare Workers Builds deploys `workers/api` with `npx wrangler deploy`, using `workers/api/wrangler.jsonc` (bindings STATE KV, AI, vars TEAM, AUD, HA_URL, SITE_ORIGIN). Secrets stay in the dashboard. Don't upload by hand: the next push would overwrite it. Change bindings or vars in `wrangler.jsonc`, not the dashboard.

## Files

| File | Purpose |
|------|---------|
| `index.html` | Launcher — status strip, koan, Work/Life/Systems tiles, capture box, mini HA dash, ⌘K search |
| `training.html` | Training page — static shell; data from `api.shaunzen.com/training` after sign-in (no training data in this public repo) |
| `finance.html` | Finance page — static shell; data from `api.shaunzen.com/finance/summary` after sign-in; uploads encrypted in the browser (no financial data in this public repo) |
| `books.html` | Reading page — static shell; all data comes from `api.shaunzen.com/books` after sign-in (no reading data in this public repo) |
| `workers/api/worker.js` | Source of the `api.shaunzen.com` worker |
| `server/finance/` | finance-sync for `finance.html`: decrypts uploads, parses Macquarie/Vanguard exports, publishes monthly summaries (see its README). Code only; data lives on the home server under `~/finance` |
| `server/install-agent.sh` | Installs heartbeat/inbox agent + terminal home-screen tags on the home server |
| `manifest.json` | PWA manifest |
| `sw.js` | Service worker — caches the launcher shell |
| `.well-known/appspecific/com.tesla.3p.public-key.pem` | Tesla Fleet API public key — must stay |
| `CNAME` | `shaunzen.com` |

## Emailed receipts

Email Routing sends `receipts@shaunzen.com` to the worker's `email()` handler. Only senders listed in the dashboard var `RECEIPT_FROM` are kept (stored raw in KV as `rcpt:<id>`, 14-day expiry); everything else is rejected. The home server polls `/agent/receipts` with `RECEIPTS_SECRET` every 2 minutes, drops each email into Paperless's consume folder as `.eml` (Paperless converts it with local Tika + Gotenberg), then POSTs `/agent/receipts/done` so it's deleted from KV. Never put the allowed addresses in this repo.
