# Self-hosting Recall on your own infrastructure

Recall is meant to be **cloned and run by anyone** — a third-party player for *your* own
subscribed TLDR newsletters, piped through *your* Gmail, on *your* hardware, across every
device it supports (web, Electron desktop, Expo mobile). Nothing here talks to a TLDR-owned
API; the whole point is that you own the pipeline end to end (ADR-0004).

This is the step-by-step playbook. Read [SKILL.md](SKILL.md) first for the invariants and
gates, and [SEAMS.md](SEAMS.md) for what each swappable seam is.

**The fastest path is the `setup-recall` skill** (`.claude/skills/setup-recall/`) — it walks
you through everything below interactively (how far back to import, which editions, how often
to sync, and the secure secret wiring). This file is the reference the skill automates; use it
directly if you'd rather run the steps by hand.

**Golden rule:** CI runs **keyless** (degraded, FTS-only search — ADR-0003), so it will *not*
catch a misconfigured embedder or a broken Gmail pull. Verify locally against the SKILL.md
gates before you deploy.

---

## 1. Point Recall at your Gmail  (the source — ADR-0004)

Recall reads a folder of raw `.eml` files (`GmailExportSource`); `recall gmail-dump` fills
that folder from your inbox over the Gmail API. You need a **read-only** Gmail OAuth client,
created once, locally:

1. In the [Google Cloud Console](https://console.cloud.google.com/) create a project, enable
   the **Gmail API**, and create an OAuth client of type **Desktop app**. Download its JSON.
2. Put it at `~/.recall/gmail_credentials.json` (outside the repo — never committed).
3. Run the pull once to complete the OAuth consent flow in your browser:
   ```sh
   cd backend && uv sync --group gmail
   uv run recall gmail-dump          # opens a browser; caches a token at ~/.recall/gmail_token.json
   ```
   The scope is `gmail.readonly` — Recall can read your TLDR mail and nothing else. The OAuth
   **client secret stays on this machine**.

Prefer not to create a Cloud OAuth client? A one-time Google Takeout mbox works for the
backfill: `uv run recall mbox-split ~/Downloads/takeout.mbox`.

## 2. Do the initial import

`recall sync` is the whole pipeline in one command — pull new Gmail → ingest → embed:

```sh
uv run recall sync --lookback 1y            # 3m | 1y | all  (default 1y)
uv run recall sync --lookback 1y --exclude founders   # skip editions you don't want
```

`--lookback` sets both the Gmail `newer_than:` window and the ingest `since` date. Ingest is
idempotent (rerun-safe): re-running never duplicates content, and each distinct tracking link
is resolved **at most once ever** (`url_resolutions`), so only the very first large import
touches TLDR's link tracker. `--exclude` filters editions post-parse (default: all editions).

## 3. Bring your own embedder key

Semantic search needs embeddings. Set your own OpenAI-compatible key in the repo-root `.env`:

- `EMBEDDING_API_KEY=…`, `RECALL_EMBED_MODEL=text-embedding-3-small`, `RECALL_EMBED_DIM=1536`.
- With **no** key, search runs FTS-only and self-upgrades the moment embeddings exist
  (ADR-0003). A Qwen/local backend slots in via `QWEN_ENDPOINT` (`RECALL_EMBED_BACKEND=qwen`).
- Changing model at the **same dim** = backfill under the new model name + flip config;
  **different dim** = a real migration (spec §7.5).

## 4. Make it live (the server-side scheduler — ADR-0005)

So the API keeps itself fresh with no machine kept running, opt into the built-in scheduler:

1. Give the deployed API your **own read-only** Gmail refresh token as a secret — the token
   JSON from step 1 (`~/.recall/gmail_token.json`), pasted into `GMAIL_TOKEN_JSON`. The client
   secret does **not** go to the server.
2. Set:
   - `RECALL_SCHEDULER_ENABLED=true`
   - `RECALL_SYNC_INTERVAL=24h`   (`24h | 48h | 1w`)
   - `RECALL_SYNC_LOOKBACK=1y`
   - `RECALL_SYNC_EXCLUDE_EDITIONS=` (comma-separated edition keys, optional)
   - `RECALL_ADMIN_TOKEN=…`        (a strong random secret — now load-bearing)
3. The API image installs the `gmail` group (`uv sync --group gmail`, already in the
   Dockerfile) so it can pull.
4. Verify (both send header `X-Admin-Token: <RECALL_ADMIN_TOKEN>`): `GET /admin/status` shows
   the last run + freshness; `POST /admin/sync` kicks an incremental run on demand.

**Don't want credentials on the server?** Leave `RECALL_SCHEDULER_ENABLED=false` and drive
syncs from your own machine instead — an OS timer running `recall sync` against the remote
`DATABASE_URL` (templates in `.claude/skills/setup-recall/resources/`). No creds ever leave
your box; "live" then means "while that machine is on."

## 5. Analytics → your own PostHog  (optional, env-only)

Same vendor, your project — **no code change**:

- `VITE_POSTHOG_KEY=phc_…` (your **project** key, the public `phc_`, not a personal `phx_`).
- `VITE_POSTHOG_HOST` only if you're not on US cloud (`https://eu.i.posthog.com`, or your
  self-hosted host). Default `https://us.i.posthog.com`.
- These live in the repo-root `.env` and, on the web deploy, must be set as **build args**:
  Vite bakes `VITE_*` at build time, so changing the key requires a web rebuild.

The typed taxonomy (`events.ts`), decline-by-default consent + DNT gating, and the no-PII
contract are vendor-agnostic and stay as-is. A different vendor = one new sink implementing
the `capture(event, props)` facade in `frontend/src/analytics/`, selected in `index.ts` — do
not touch `events.ts` or the component call sites.

## 6. Deploy target  (Railway is just the reference)

Any host providing these runs Recall (full reference in [SEAMS.md](SEAMS.md) § Deploy target):

1. **Postgres with pgvector** (migration 0001 runs `CREATE EXTENSION IF NOT EXISTS vector`).
2. **API**: build `backend/Dockerfile` (runs `alembic upgrade head` before uvicorn), env per
   `.env.example` (`DATABASE_URL` uses the `postgresql+psycopg://` scheme), healthcheck
   `GET /health`.
3. **Web**: build `frontend/Dockerfile` (or any static host for `vite build` output) with
   `VITE_API_BASE_URL` baked at build time.
4. **CORS**: set `CORS_ALLOW_ORIGINS` to your web origin (+ `file://`/`null` for the
   desktop/mobile shells), optionally `CORS_ALLOW_ORIGIN_REGEX` for dev-LAN origins.
5. **Data**: `recall seed` (demo fixture) or a real `recall sync` against `DATABASE_URL`.

A one-command local full stack (db + api + web) is in `docker-compose.yml`
(`docker compose --profile full up`).

## 7. Query your Library from an agent  (the MCP server — optional)

A read-only [FastMCP](https://gofastmcp.com) server exposes your Library to agents. Tools:

| Tool | What it does |
|---|---|
| `search_library` | Hybrid (lexical + semantic) search, with optional type / edition / category / starred filters |
| `browse_library` | The Library newest-first with the same filters (no query) |
| `get_articles` | Specific Content by id |
| `open_recall_url` | Resolve a Recall web URL — any search/filter address-bar link, or the `?ids=…` link from the UI's **Copy for agent** |
| `list_filters` | Valid type / edition / category values |
| `fetch_full_text` | An article's full text via crawl4AI — **stdio only** |

Every listing returns `recall_url`: the same view as a web-app link. The web app, the paste and
the tools share one query-param grammar (`backend/recall/urlquery.py` ⇄
`frontend/src/urlState.ts` — change one, change both):
`?view=search&q=…&type=…&edition=…&category=…&starred=1` and `?ids=<uuid>,<uuid>`.

**Two transports, same tools:**

- **By URL (streamable HTTP)** — set `RECALL_MCP_ENABLED=true` on the API (the image already
  installs the `mcp` group) and `RECALL_PUBLIC_WEB_URL` to your web origin; agents connect to
  `https://<api-host>/mcp`. Stateless, read-only, **unauthenticated like the rest of the read
  API** — don't enable it on a deployment whose Library you consider private. No
  `fetch_full_text` here: the API host never fetches arbitrary URLs or runs a browser.
  `claude mcp add --transport http recall https://<api-host>/mcp`
- **Locally (stdio)** — `recall-mcp`, pointed at `DATABASE_URL`, adds `fetch_full_text`
  (crawl4AI's headless browser stays on your machine):

  ```sh
  cd backend && uv sync --group mcp --group crawl && uv run crawl4ai-setup
  ```

  The `setup-recall` skill prints the exact `claude_desktop_config.json` block; a template is
  in `.claude/skills/setup-recall/resources/`.

**The selection hand-off:** tick the checkboxes next to articles in Library / Search →
**Copy for agent** → paste into the agent. The paste leads with a `?ids=…` link that
`open_recall_url` resolves, followed by a plain title/url list for agents without the server.

---

## Self-host checklist

- [ ] Read-only Gmail OAuth client created locally; `recall gmail-dump` completed the flow.
- [ ] Initial `recall sync --lookback …` populated real Content; `embed-backfill` (run by
      `sync`) makes hybrid search return vector hits.
- [ ] `EMBEDDING_API_KEY` set (or accepting FTS-only per ADR-0003).
- [ ] For "live": `RECALL_SCHEDULER_ENABLED=true`, `GMAIL_TOKEN_JSON` set to your **own
      read-only** token, `RECALL_ADMIN_TOKEN` set to a strong secret; `GET /admin/status`
      shows a recent successful run.
- [ ] `VITE_POSTHOG_KEY` points at your project and is set as a **build arg** on the web
      deploy (only if you want analytics).
- [ ] Secrets rotated/re-issued from `.env.example` — your own `EMBEDDING_API_KEY`,
      `RECALL_ADMIN_TOKEN`, `DATABASE_URL`. `.env`, `~/.recall/`, `*.eml`, `*.mbox`,
      `samples/` stay gitignored — never ship your inbox or keys.
- [ ] `CORS_ALLOW_ORIGINS` set to your web origin(s) (+ `file://`/`null` for desktop/mobile).
- [ ] All gates green (SKILL.md) — and because **CI is keyless**, verify the embedder and the
      Gmail pull locally, where your real key + token are present.
