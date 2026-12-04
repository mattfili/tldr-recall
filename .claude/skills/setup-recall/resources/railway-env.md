# Railway env checklist (one reference host — Railway is not a dependency)

Set these on the **api** service. `VITE_*` are baked into the **web** build at build time,
so set them as build args on the web service and rebuild when they change.

## api service

| Variable | Required | Notes |
| --- | --- | --- |
| `DATABASE_URL` | yes | `postgresql+psycopg://…` (convert Railway's `postgres://`). |
| `EMBEDDING_API_KEY` | for hybrid search | Your own OpenAI-compatible key. Without it: FTS-only (ADR-0003). |
| `RECALL_EMBED_MODEL` / `RECALL_EMBED_DIM` | defaults ok | `text-embedding-3-small` / `1536`. |
| `CORS_ALLOW_ORIGINS` | yes | Your web origin(s) + `file://` + `null` (desktop/mobile shells). |
| `CORS_ALLOW_ORIGIN_REGEX` | optional | LAN-dev origins (e.g. the Expo dev server). |

### Go live (server-side scheduler — ADR-0005, opt-in)

| Variable | Notes |
| --- | --- |
| `RECALL_SCHEDULER_ENABLED` | `true` to self-sync. |
| `RECALL_SYNC_INTERVAL` | `24h` \| `48h` \| `1w`. |
| `RECALL_SYNC_LOOKBACK` | `3m` \| `1y` \| `all`. |
| `RECALL_SYNC_EXCLUDE_EDITIONS` | comma-separated edition keys (optional). |
| `RECALL_ADMIN_TOKEN` | strong random secret; guards `/admin/sync` + `/admin/status`. |
| `GMAIL_TOKEN_JSON` | your OWN read-only Gmail token JSON (the OAuth client secret never leaves your laptop). |

The api image installs the `gmail` group (Dockerfile) so the scheduler can pull.

## web service (build args — Vite bakes these)

| Variable | Notes |
| --- | --- |
| `VITE_API_BASE_URL` | the api service URL. |
| `VITE_POSTHOG_KEY` | optional; your PostHog **project** key (`phc_…`). |
| `VITE_POSTHOG_HOST` | only if not US cloud. |
