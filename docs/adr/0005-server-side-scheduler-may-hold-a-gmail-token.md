# The server-side scheduler may hold your own read-only Gmail token

## Context

ADR-0004 makes your Gmail the permanent source. To keep the Library *live*, new issues have
to be pulled on a cadence rather than by a human running three CLI commands. The original
posture was explicit: **"the backend never stores Gmail credentials"** — the pull job
(`recall gmail-dump`) ran on the operator's own laptop against a remote `DATABASE_URL`, so
the deployed API held no credentials at all.

That posture is safest for a *shared* demo, but it means "live" requires a machine the
operator keeps running. A self-hoster on their own box (Railway, a VPS) reasonably wants
the deployed API to keep itself fresh with **no second machine**. The realistic ways to do
that all put a Gmail credential somewhere on the server.

## Decision

Recall ships an **opt-in, off-by-default** server-side scheduler
(`RECALL_SCHEDULER_ENABLED`). When enabled, the FastAPI process runs the sync
(`gmail-dump → ingest → embed-backfill`) on `RECALL_SYNC_INTERVAL` from within its
`lifespan`, and exposes an admin-guarded `POST /admin/sync` (and `GET /admin/status`)
protected by `RECALL_ADMIN_TOKEN`.

To do so, the deployed API may hold the operator's **own Gmail OAuth refresh token**,
supplied as the `GMAIL_TOKEN_JSON` env secret and consumed by `gmail_dump._build_service`.
This **relaxes** the prior "backend never stores Gmail credentials" stance. It is bounded:

- The token is minted with the **read-only** scope (`gmail.readonly`) only.
- The OAuth **client secret** is never uploaded — it stays on the machine that ran the
  one-time local OAuth flow. Only the resulting refresh token reaches the server.
- It is the operator's **own** single-user instance and **own** token — not a shared
  service holding third parties' credentials.
- The default is **off**; leaving it off preserves the original no-creds-on-server model
  (drive syncs from your laptop / a local OS timer against the remote `DATABASE_URL`).

## Considered Options

- **Local scheduler only (rejected as the default).** An OS timer (launchd/systemd/cron)
  runs `recall sync` from the operator's machine; no credentials on the server. Safest, but
  not "live" without a machine kept on — which is exactly what a self-hoster wants to avoid.
  Retained as a documented alternative, not the primary path.
- **GitHub Actions / external cron (rejected).** Moves the Gmail token into CI secrets — a
  worse trust boundary than the operator's own single-user server, and couples liveness to
  a third-party runner.

## Consequences

- `RECALL_ADMIN_TOKEN` (previously declared-but-unused) becomes load-bearing: it guards
  the sync trigger and the status endpoint. Set it whenever the scheduler is enabled.
- The API image must install the `gmail` dependency group (the Dockerfile does
  `uv sync --group gmail`) so the server can perform the pull. crawl4AI is **not** added to
  the API image (ADR-scope: crawling is on-demand via the MCP process only).
- The scheduler runs the blocking sync in a thread executor so it never blocks the event
  loop; runs remain idempotent (rerun-safe) and are recorded in `ingest_runs`, surfaced by
  `GET /admin/status` for freshness.
- CI and tests keep the scheduler off by default, so no timer spins up during the gates.
