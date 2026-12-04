---
name: setup-recall
description: Interactive first-run setup for a self-hoster who just cloned Recall — secure Gmail wiring, the initial import (how far back, which editions), the sync cadence, secrets, going live with the server-side scheduler, and the optional MCP server. Use when someone wants to set up Recall, do the initial import, onboard after cloning, connect their Gmail, or "make it live". The reference playbook it automates is .claude/skills/develop-recall/SELF-HOSTING.md.
---

# Set up Recall (initial import + go live)

Walk a new self-hoster from a fresh clone to a live Recall reading **their own** subscribed
TLDR newsletters, via **their own** Gmail (ADR-0004), on **their own** infrastructure. This
skill is the interactive front-end to [SELF-HOSTING.md](../develop-recall/SELF-HOSTING.md) —
read that for the full reference. Run the steps in order; **ask the user the choices below with
AskUserQuestion**, then run the commands for them.

Before touching Gmail or secrets, load the **develop-recall** skill so you respect the repo's
invariants and gates. Never commit `.env`, `~/.recall/`, `*.eml`, `*.mbox`, or any token.

## 0. Preflight

- Confirm prereqs: `uv`, Node 22+, and a Postgres with pgvector reachable via `DATABASE_URL`
  (local: `docker compose up -d db`).
- Run `cd backend && uv run recall doctor`. Fix whatever it flags (DB reachable, pgvector
  present, migrations current, embedder key, Gmail token) before continuing.
- `uv run alembic upgrade head` if migrations aren't current.

## 1. Secure Gmail setup (read-only)

Guide them (do NOT do this for them — it needs their Google account):

1. Google Cloud Console → new project → enable the **Gmail API** → create an OAuth client of
   type **Desktop app** → download the JSON.
2. Save it as `~/.recall/gmail_credentials.json` (outside the repo — gitignored territory).
3. Complete the one-time consent flow locally:
   `cd backend && uv sync --group gmail && uv run recall gmail-dump`
   — a browser opens; the scope is `gmail.readonly`. A token is cached at
   `~/.recall/gmail_token.json`. The OAuth **client secret stays on their machine**.

If they'd rather not create an OAuth client, offer the Google Takeout path:
`uv run recall mbox-split ~/Downloads/takeout.mbox`.

## 2. Ask: how far back? (AskUserQuestion)

- **1 year (recommended default)** · **3 months** (lighter first import) · **All time**
  (everything TLDR has sent you). → sets `--lookback {1y|3m|all}`.
- Note the tradeoff for "all time": the first import resolves many tracking links, but
  `url_resolutions` caches one hit per link *ever*, so it's a one-time cost.

## 3. Ask: which newsletters? (AskUserQuestion)

- **All editions (recommended default)**, or **Exclude some**. If excluding, collect edition
  keys (e.g. `founders`, `ai`) → `--exclude founders ai` and `RECALL_SYNC_EXCLUDE_EDITIONS`.

## 4. Ask: how often should it sync? (AskUserQuestion)

- **Daily (recommended default)** · **Every 48h** · **Weekly** → sets `RECALL_SYNC_INTERVAL`
  to `24h | 48h | 1w`.

## 5. Secrets (write to the repo-root `.env`)

- `EMBEDDING_API_KEY` — their own OpenAI-compatible key (without it, search is FTS-only per
  ADR-0003 and self-upgrades once a key + embeddings exist).
- `DATABASE_URL` — `postgresql+psycopg://…`.
- `RECALL_ADMIN_TOKEN` — generate a strong random secret (e.g.
  `python -c "import secrets; print(secrets.token_urlsafe(32))"`). Required for the scheduler.
- Confirm `.env` is gitignored (it is). Never echo secret values back into the transcript.

## 6. Run the initial import

`cd backend && uv run recall sync --lookback <choice> [--exclude ...]`
— pull → ingest → embed, idempotent. Report the per-stage counts. If it's a big "all time"
import, tell them it may take a while and is safe to re-run.

## 7. Go live (server-side scheduler — ADR-0005)

If they want it live without keeping a machine on:

1. Put their **own read-only** Gmail token (`~/.recall/gmail_token.json`) into the host as the
   `GMAIL_TOKEN_JSON` secret. The client secret does **not** go to the server.
2. Set on the API service: `RECALL_SCHEDULER_ENABLED=true`,
   `RECALL_SYNC_INTERVAL=<choice>`, `RECALL_SYNC_LOOKBACK=<choice>`,
   `RECALL_SYNC_EXCLUDE_EDITIONS=<comma-separated>`, `RECALL_ADMIN_TOKEN=<secret>`.
3. Verify (header `X-Admin-Token: <RECALL_ADMIN_TOKEN>`): `GET /admin/status` shows a recent
   successful run; `POST /admin/sync` kicks one on demand.

Prefer no credentials on the server? Skip this and install a local timer instead — copy the
right template from `resources/` (`launchd` on macOS, `systemd` on Linux, or the cron line)
to run `recall sync` on their own machine against the remote `DATABASE_URL`.

## 8. Optional: the MCP server (query your Library from an agent)

Two ways, same read-only tools (search / browse / get by id / open a Recall URL / list filters
— details in SELF-HOSTING.md §7):

- **By URL** (if they deployed the API): set `RECALL_MCP_ENABLED=true` and
  `RECALL_PUBLIC_WEB_URL=<their web origin>` on the API service, then
  `claude mcp add --transport http recall https://<api-host>/mcp`. Tell them it is
  unauthenticated, like the read API.
- **Locally over stdio** (adds `fetch_full_text`):

  ```sh
  cd backend && uv sync --group mcp --group crawl && uv run crawl4ai-setup
  ```

  Then give them the `claude_desktop_config.json` block from
  `resources/claude_desktop_config.json`, with `<repo>` and `DATABASE_URL` filled in.

Show them the hand-off: tick articles in Library / Search → **Copy for agent** → paste.

## 9. Wrap up

Summarize what was set (lookback, editions, cadence, live-or-local, MCP yes/no), confirm
`recall doctor` is green, and point them at SELF-HOSTING.md for anything deeper. Do a final
gitignore check — no secrets, tokens, or `.eml`/`.mbox` staged.
