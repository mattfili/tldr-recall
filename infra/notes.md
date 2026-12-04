# Railway — hosted demo (issue #28, spec §12.2)

Provisioned 2026-06-11 via the Railway CLI/API. **GitHub-connected: merges to `main` auto-deploy both app services.**

## Project

| Thing | Value |
|---|---|
| Workspace | Matt Fili's Projects (`2884348b-0b3a-4f78-a282-3a80d9f8ed27`) |
| Project | `tldr-recall` (`ac2b90d9-f5cc-45a6-8cde-c72a51dea226`) |
| Environment | `production` (`4b1ababb-fc73-43db-8a99-f78f48fce923`) |
| **Web (shareable URL)** | https://tldr-recall.up.railway.app (canonical; the generated `web-production-f5d0f.up.railway.app` also still resolves) |
| **API** | https://api-production-9cb1.up.railway.app |

## Services

1. **Postgres** (`df82aac2-…`) — Railway PostgreSQL template (volume + TCP proxy included).
   Migration `0001` runs `CREATE EXTENSION IF NOT EXISTS vector;` on first API deploy; if the
   image ever lacks pgvector, swap the service image to `pgvector/pgvector:pg16` *before* the
   first deploy. `content_embeddings` dimension matches `RECALL_EMBED_DIM` (1536).
2. **api** (`16202fe7-…`) — GitHub `mattfili/tldr-recall` @ `main`, rootDirectory `backend`,
   built from `backend/Dockerfile`. **Migrations run on every deploy** (image CMD =
   `alembic upgrade head && uvicorn`). Healthcheck `/health`.
3. **web** (`e4182993-…`) — GitHub `mattfili/tldr-recall` @ `main`, rootDirectory `frontend`,
   built from `frontend/Dockerfile` (Vite build → Caddy file server). `VITE_API_BASE_URL` and
   `VITE_POSTHOG_KEY` are baked at **build** time via Docker ARG (Vite semantics — changing
   either means a web *rebuild*, not just a restart).

## Environment variables (names only — values live exclusively in Railway env)

- **api**: `DATABASE_URL` — the reference
  `postgresql+psycopg://${{Postgres.PGUSER}}:${{Postgres.PGPASSWORD}}@${{Postgres.RAILWAY_PRIVATE_DOMAIN}}:5432/${{Postgres.PGDATABASE}}`
  (private networking; the `+psycopg` scheme SQLAlchemy 2 requires — the template's raw
  `postgres://` URL is not accepted), `EMBEDDING_API_KEY`, `RECALL_ADMIN_TOKEN`,
  `CORS_ALLOW_ORIGINS` (JSON list — both web origins `https://tldr-recall.up.railway.app` +
  `https://web-production-f5d0f.up.railway.app`, plus `http://localhost:5173`, `file://`,
  `null`; **a new web domain must be added here or the browser blocks every API call**),
  `CORS_ALLOW_ORIGIN_REGEX` (LAN-dev origins for the Expo shell hitting the hosted API),
  **MCP** — `RECALL_MCP_ENABLED=true` + `RECALL_PUBLIC_WEB_URL=https://tldr-recall.up.railway.app`
  (the read-only FastMCP server at **https://api-production-9cb1.up.railway.app/mcp**), and the
  **daily sync** set — `RECALL_SCHEDULER_ENABLED=true`, `RECALL_SYNC_INTERVAL=24h`,
  `RECALL_SYNC_LOOKBACK=3m`, `GMAIL_TOKEN_JSON` (enabled 2026-12-04; see below).
- **web**: `VITE_API_BASE_URL` → the API domain; `VITE_POSTHOG_KEY` → the PostHog project
  key (#24). **Analytics is enabled on the demo** (consent-gated, no-PII, anonymous device
  id); host defaults to `us.i.posthog.com` (no `VITE_POSTHOG_HOST` set). Unset the key and
  rebuild to disable.

## Populating / keeping the DB fresh

Two ways to get your Gmail newsletters into the DB (ADR-0004/0005):

**A — from your laptop** (no credentials on the server). Public connection string: Railway
dashboard → Postgres → Connect → "Public Network" (or `railway connect`); convert the scheme
to `postgresql+psycopg://`. (Needs a TCP proxy on the Postgres service — see the note under B.)

```bash
cd backend && uv sync --group gmail
DATABASE_URL="postgresql+psycopg://<public-conn>" uv run recall sync --lookback 1y
```

**B — server-side scheduler** (live, no laptop needed — ADR-0005). Set on the `api` service:
`RECALL_SCHEDULER_ENABLED=true`, `RECALL_SYNC_INTERVAL=24h`, `RECALL_ADMIN_TOKEN=<secret>`,
and `GMAIL_TOKEN_JSON=<your own read-only Gmail token JSON>`. The API self-syncs on the
interval; both `GET /admin/status` (freshness) and `POST /admin/sync` (kick a run) are
guarded by header `X-Admin-Token: <RECALL_ADMIN_TOKEN>`. The `api` image installs the
`gmail` group so it can pull.

**The demo runs on B since 2026-12-04.** Things that will bite:

- **The Gmail token expires every ~7 days while the Google OAuth app is in "Testing".** The
  scheduled sync then fails at the pull (`GET /admin/status` → `last_run.error`). Durable fix:
  Google Cloud Console → OAuth consent screen → **Publish app** (to "In production"), re-run
  `recall gmail-dump` locally to mint a token that no longer expires, and update the secret:
  `python3 -c "import json,os;print(json.dumps(json.load(open(os.path.expanduser('~/.recall/gmail_token.json'))),separators=(',',':')),end='')" | railway variable set GMAIL_TOKEN_JSON --stdin --service api`
- The token JSON is Google's authorized-user format, so it **does** carry the OAuth client
  id + secret alongside the refresh token (refreshing needs them). Treat it as a credential.
- The interval timer restarts on every deploy (first run = deploy time + 24h), and the
  container's `GMAIL_EXPORT_DIR` is ephemeral, so the first sync after a deploy re-downloads
  the whole lookback window (ingest still skips what it has; links are never re-resolved).
- The Postgres service has **no public TCP proxy** any more — "A" below needs
  `railway ssh` (register a key with `railway ssh keys add`) or a temporary proxy.

Just want the demo dataset? `uv run recall seed` against the same `DATABASE_URL`.

## Desktop installers (§12.1, #29)

`cd desktop && npm run dist` (mac .dmg) / `npm run dist:win` (NSIS .exe) → `desktop/release/`
(gitignored). v1 builds are **unsigned** and require zero secrets. Signing/notarization env
vars and config switches are documented in `desktop/README.md` — documented, not executed.
Founder-demo builds bake the hosted API:
`VITE_API_BASE_URL=https://api-production-9cb1.up.railway.app npm run dist`.
Auto-update (electron-updater) is out of scope for v1.

## Operating notes

- Deploys: merge to `main` → both `api` and `web` rebuild. Manual: `railway redeploy --service <name>`.
- Logs: `railway logs --service api --lines 200`. Status: `railway deployment list --json`.
- Desktop (§13 option A): cut founder builds with
  `VITE_API_BASE_URL=https://api-production-9cb1.up.railway.app npm run dist` (see #29 / desktop docs).
- Gmail credentials: by default the pull runs from your own machine and the server stores no
  Gmail credentials. If you enable the server-side scheduler (ADR-0005), the `api` service
  holds your OWN read-only refresh token via `GMAIL_TOKEN_JSON` (the OAuth client secret never
  leaves your laptop).
- Signing/notarization secrets for installers are documented with #29 (desktop), not here.
