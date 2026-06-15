# Migrating Recall to your own backends

Recall ships wired to the original operator's environment — a Gmail-export corpus, an
OpenAI-compatible embedder, a demo PostHog project, the reference Railway deployment. Every
one of those is a **seam** (the reference description of each is in [SEAMS.md](SEAMS.md)). A
handoff swaps *environment* plus, at most, *one new class* — never the downstream pipeline,
the schema, or the frontend. This file is the step-by-step playbook; read [SKILL.md](SKILL.md)
first for the invariants and gates, and SEAMS.md for what each seam is.

**Golden rule:** CI runs **keyless** (degraded, FTS-only search — ADR-0003), so it will *not*
catch a misconfigured embedder or content source. Verify every swap locally against the gates
in SKILL.md before you deploy.

The two flips this repo was built to receive are **§1 (content source → your content API)**
and **§2 (analytics → your PostHog)**. The rest are sketched in §3.

---

## 1. Content source → your own content API  (the headline flip)

**Today:** `gmail_export` reads RFC822 `.eml` files from `GMAIL_EXPORT_DIR`.
**Target:** a first-party REST feed — the `tldr_rest` source named in config but **not yet
implemented** (`base.py` says concrete sources land later; only `gmail_export` exists).

What you actually write:

1. **`backend/recall/ingestion/tldr_rest.py`** — one class, `source_kind = "tldr_rest"`, with
   the whole protocol: `fetch(self, since: date | None) -> Iterable[RawIssue]` (`base.py:43`).
   Map your API payload onto the `RawIssue / RawSection / RawArticle` DTOs (`base.py`). Honor
   `since` (`published_at >= since`; `None` = everything) and be **tolerant** — one bad record
   logs a warning and is skipped, never kills the run (mirror `gmail_export.py`).
2. **`source_ref` must be a STABLE per-issue id** from your API — the pipeline keys issue
   idempotency on it (`pipeline.py`); a value that changes between runs re-creates issues.
   `edition_key` must be one of `tldr | ai | founders` (other editions auto-create, but the
   parser/classifier expect these labels — extend deliberately).
3. **Wire selection — it is hardcoded today.** The `RECALL_INGEST_SOURCE` field exists
   (`config.py:40`) but **nothing reads it**: both `pipeline.py:367` and `cli.py:65` construct
   `GmailExportSource()` directly. Add a `factory.py` next to the protocol — mirror
   `embeddings/factory.py` — that dispatches on `settings.recall_ingest_source`, then point
   both call sites at the factory. (This is the seam SEAMS.md describes; building it *is* part
   of this migration.)
4. **Do not touch the pipeline.** `parser` / `resolve` / `classify` / `pipeline` are
   source-agnostic and must stay that way (SKILL.md invariant). Tracking-link resolution still
   caches one network hit per distinct URL **ever** (`url_resolutions`); sponsor blocks are
   still never stored; dedupe is still global on `sha256(resolved URL)`, first-seen-wins
   editorial text (ADR-0001). If your API already returns canonical URLs, `resolve` is a near
   no-op — still safe to leave in.
5. **Run it** (after wiring step 3):
   `RECALL_INGEST_SOURCE=tldr_rest uv run recall ingest --since <date> [--replace]`, then
   `uv run recall embed-backfill --backend cloud`. Ingest is idempotent — rerun freely.
   `--replace` wipes demo Content but preserves `url_resolutions` / editions / categories.

**Tests:** add cases the way the `parser` goldens run over the local corpus (TESTING.md). The
existing goldens skip in CI; yours should too unless you commit a synthetic fixture.

---

## 2. Analytics → your own PostHog instance

**(a) Same vendor, your project — the common case, NO code change.** Point the keys at your
PostHog project:

- `VITE_POSTHOG_KEY=phc_…` (your **project** key — the public `phc_`, not a personal `phx_`).
- `VITE_POSTHOG_HOST` only if you are not on US cloud (`https://eu.i.posthog.com`, or a
  self-hosted ingest host). Default is `https://us.i.posthog.com`.
- These live in the **repo-root `.env`** (read by both backend and frontend — `vite.config.ts`
  sets `envDir: ".."`). On the web deploy they must be set as **build args**: Vite bakes
  `VITE_*` at build time, so changing the key requires a web rebuild (`infra/notes.md`).

That is the entire swap. The typed taxonomy (`events.ts`: `search_performed`, `result_open`,
`article_open`, `save_toggled`, `article_shared`), the decline-by-default consent + DNT gating,
and the no-PII contract are vendor-agnostic and stay as-is.

**(b) Different vendor.** Write one new sink implementing the `capture(event, props)` facade in
`frontend/src/analytics/` — `posthog.ts` is the reference sink and the **only** file that
imports the vendor SDK — and select it in `index.ts`. Do **not** touch `events.ts` or the
component call sites. Keep the dynamic-import-on-the-enabled-path so the SDK never loads when
analytics is off.

**Server-side events (optional, deferred).** `POSTHOG_KEY` / `POSTHOG_HOST` /
`RECALL_ANALYTICS_ENABLED` exist in `config.py` but **no server SDK is installed** — capturing
backend events (ingest/embed runs) means adding the SDK + a server sink. Not required for a
handoff; the client `phc_` key already captures every user interaction.

---

## 3. The other seams (brief — full reference in SEAMS.md)

- **Embedder / Reranker** (`RECALL_EMBED_BACKEND`) — same dim, new model = backfill under the
  new model name, then flip config. **Different dim = a real migration** (the `vector(N)`
  column changes; spec §7.5). A Qwen/local backend slots in via `QWEN_ENDPOINT`. ADR-0003: with
  no key, search is FTS-only and self-upgrades the moment `embed-backfill` runs.
- **Auth** — swap the single-user stub for a real `AuthProvider.current_user(request)`. **No
  schema change**: all per-reader state already keys on `user_id`. The admin surfaces use
  `RECALL_ADMIN_TOKEN`, independent of user auth.
- **Deploy target** — the portable contract is SEAMS.md § Deploy target (Postgres + pgvector,
  the two Dockerfiles, `VITE_API_BASE_URL` baked at build, CORS plumbing). Railway
  (`infra/notes.md`) is one reference deployment, not a dependency.

---

## Handoff checklist

- [ ] `tldr_rest` source implemented **and** selected via a `factory.py` (not hardcoded)
- [ ] `recall ingest` populates real Content; `recall embed-backfill` makes hybrid search return vector hits
- [ ] `VITE_POSTHOG_KEY` points at your project and is set as a **build arg** on the web deploy
- [ ] Secrets rotated and re-issued from `.env.example` — new `EMBEDDING_API_KEY`,
      `RECALL_ADMIN_TOKEN`, `DATABASE_URL`. The operator's `.env` is gitignored and never shipped.
- [ ] `CORS_ALLOW_ORIGINS` set to your web origin(s) (+ `file://`/`null` for desktop/mobile shells)
- [ ] All gates green (SKILL.md) — and because **CI is keyless**, verify the embedder and the new
      source locally, where a real key is present
