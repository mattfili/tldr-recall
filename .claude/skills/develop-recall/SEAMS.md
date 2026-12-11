# The swappable seams

Every external dependency sits behind a protocol with a config-selected implementation.
**No module imports a concrete backend** — that rule is what makes each swap a single new
class plus an env var. Factories live next to their protocols.

> **Self-hosting / handing this repo off?** This file describes *what each seam is*;
> [SELF-HOSTING.md](SELF-HOSTING.md) is the *step-by-step playbook* for running Recall on your
> own infrastructure — pointing it at your Gmail, going live, and flipping analytics/deploy to
> your own environment. The interactive `setup-recall` skill automates it.

## Ingestion source (`backend/recall/ingestion/`)

- **Protocol**: `IngestionSource.fetch(since) -> Iterable[RawIssue]` (`base.py`, with the
  `RawIssue/RawSection/RawArticle` DTOs). Selected by `RECALL_INGEST_SOURCE` via
  `ingestion/factory.py` (mirrors `embeddings/factory.py`).
- **The source is your Gmail** (ADR-0004): `gmail_export.py` reads RFC822 `.eml` files from
  `GMAIL_EXPORT_DIR`, which `jobs/gmail_dump.py` fills from your inbox. The seam stays open
  for portability across RFC822 providers *you control*: anything that yields RFC822 bytes
  (another mail host, a Takeout archive) is one new `fetch()` implementation plus a branch in
  `factory.py` — there is no first-party-API migration target.
- **Downstream is source-agnostic and must stay that way**: `parser.py` (TLDR email HTML →
  DTOs; golden tests run over whatever corpus exists locally and skip in CI),
  `resolve.py` (tracking-link resolution, **cached in `url_resolutions` — one network hit
  per distinct link EVER**; never raises), `classify.py` (pure), `pipeline.py` (idempotent:
  issues keyed on `source_ref`; Content deduped globally on `sha256(normalized resolved
  URL)`, first-seen-wins editorial text per ADR-0001; editions/categories auto-create;
  **sponsor blocks are never stored** — CONTEXT.md). Re-running ingest is always safe.
- CLI: `recall ingest [--since] [--replace]` (`--replace` wipes demo data but preserves
  `url_resolutions`, editions, categories).

## Embedder / Reranker (`backend/recall/embeddings/`)

- **Protocols** in `base.py`; `factory.py` selects via `RECALL_EMBED_BACKEND`
  (`cloud` = any OpenAI-compatible embeddings API via `EMBEDDING_API_KEY` +
  `RECALL_EMBED_MODEL`/`RECALL_EMBED_DIM`; `fake` = deterministic, for tests/CI;
  a Qwen/local backend slots in the same way via `QWEN_ENDPOINT`).
- Rows are tagged by model name; **changing models with the same dim** = backfill under
  the new name + flip config. **Different dim** = migration (spec §7.5).
- **ADR-0003 is the safety net**: with zero embeddings or no key, search runs FTS-only
  and upgrades itself when `recall embed-backfill` runs. Tests must be mode-agnostic.

## Auth (`backend/recall/auth/`)

Reader accounts are email + password with opaque bearer sessions (`auth/accounts.py`,
`auth/passwords.py` — stdlib scrypt; tables `users.password_hash` + `user_sessions`, 0006).
The one resolution point is `api/deps.current_user_id`: a valid `Authorization: Bearer` token
→ that reader; **no token → the guest**, the seeded stub user (`auth/stub.py`), which keeps a
public instance browsable; a stale token → 401. All per-reader state (`user_content_state`,
`user_issue_state`) keys on `user_id`, so swapping in OAuth/SSO means replacing how a token
maps to a user — no schema change. Frontend half: `src/auth.ts` (token store + 401 hook),
`src/account.tsx` (`AuthProvider`, the account pane), `src/authContext.ts` (`useAuth`).
`RECALL_SIGNUP_CODE` gates sign-up. Admin surfaces use `RECALL_ADMIN_TOKEN`, independent of
reader auth. The MCP server always reads as the guest.

## Analytics (`frontend/src/analytics/`)

Typed event taxonomy behind a facade; **no component imports the vendor SDK**. No-op
unless a key is set AND consent is accepted AND DNT is off; the SDK loads via dynamic
import only on the enabled path. Swapping PostHog for anything = one new sink module.

## Platform (`frontend/src/platform/` + `desktop/` + `mobile/`)

`platform.openExternal(url)` is the one behavioral branch: web = new tab; Electron =
hardened in-app `WebContentsView` (http(s)-only — never weaken `validate-url.ts`);
mobile = native browser via a lazily-bound bridge function. A new host = a new shim
selected in `detectPlatform()`.

## Deploy target (portable contract — Railway is just the reference)

Any host providing these runs Recall:

1. **Postgres with the pgvector extension available** (migration 0001 runs
   `CREATE EXTENSION IF NOT EXISTS vector`).
2. **API**: build `backend/Dockerfile` (it runs `alembic upgrade head` before uvicorn —
   migrations-on-deploy is the contract), env per `.env.example` (`DATABASE_URL` must use
   the `postgresql+psycopg://` scheme), healthcheck `GET /health`.
3. **Web**: build `frontend/Dockerfile` (or any static host for `vite build` output) with
   `VITE_API_BASE_URL` baked at build time.
4. **CORS**: set `CORS_ALLOW_ORIGINS` to the web origin (+ `file://` and `null` for the
   desktop/mobile shells) and optionally `CORS_ALLOW_ORIGIN_REGEX` for dev-LAN origins.
   CORS here is plumbing, not security — reading needs no account; treat the API as public.
5. **Data**: populate by running `recall seed` (demo fixture) or `recall ingest` +
   `recall embed-backfill` from any machine with `DATABASE_URL` pointed at the host.

`infra/notes.md` documents the reference Railway topology; `desktop/README.md` covers
installer builds (`VITE_API_BASE_URL=<api> npm run dist`) and the documented-not-executed
signing steps; `mobile/src/env.mobile.ts` defaults the shell's API target
(`EXPO_PUBLIC_API_URL` overrides).
