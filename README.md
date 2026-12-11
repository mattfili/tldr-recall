# Recall

Recall is a reading, saving, and semantic-search client for the [TLDR](https://tldr.tech) family of newsletters — **yours to self-host**. It pipes *your* subscribed TLDR newsletters through *your* Gmail into a canonical, globally-deduplicated **Library** of **Content**, lets you browse and search your accumulated history by meaning, star what you want to return to, and (on desktop and mobile) open links in a native in-app browser. It ships from one codebase as a self-hostable web app, an Electron desktop app, and a native mobile app (Expo) — the same Library across every device. See the full [Recall Build Spec](./Recall-Build-Spec.md), the domain glossary in [CONTEXT.md](./CONTEXT.md), the decision records in [docs/adr/](./docs/adr/), and the self-host playbook in [SELF-HOSTING.md](./.claude/skills/develop-recall/SELF-HOSTING.md).

## Live demo (a reference deployment)

**https://web-production-f5d0f.up.railway.app** — one reference deployment (Railway: static web + FastAPI + Postgres/pgvector), running on a real ingested corpus with hybrid (lexical + vector) search. It's an example of what you stand up when you self-host — Railway is not a dependency (see [SELF-HOSTING.md](./.claude/skills/develop-recall/SELF-HOSTING.md) § Deploy target). Provisioning details in [infra/notes.md](./infra/notes.md).

## Prerequisites

- [uv](https://docs.astral.sh/uv/) — Python toolchain & package manager (backend targets Python 3.12)
- [Node](https://nodejs.org/) 22+ (with `npm`) — frontend (Vite + React + TS), desktop (Electron), and mobile (Expo — run via [Expo Go](https://expo.dev/go) on a device or a simulator)
- [Docker](https://docs.docker.com/get-docker/) (with Compose) — local Postgres + pgvector

## Quickstart (fresh clone)

```sh
# 1. Configuration (set EMBEDDING_API_KEY for hybrid search; everything else has defaults)
cp .env.example .env

# 2. Database — Postgres + pgvector on localhost:5432
docker compose up -d db

# 3. Backend — migrate, seed, run FastAPI on http://localhost:8000
cd backend && uv sync
uv run alembic upgrade head
uv run recall seed                                # demo dataset (44 items)
uv run recall embed-backfill --backend cloud      # optional: lights up the vector arm
uv run uvicorn recall.main:app --reload
cd ..

# 4. Frontend — Vite dev server on http://localhost:5173
cd frontend && npm ci && npm run dev
cd ..

# 5. Desktop (optional) — Electron shell with the in-app article browser
cd desktop && npm ci && npm start
cd ..

# 6. Mobile (optional) — Expo DOM-component shell (wraps the same frontend)
cd mobile && npm install && npx expo start   # Expo Go QR, or i / a for a simulator; uses the
                                             # hosted API by default — see mobile/README.md
```

Without an `EMBEDDING_API_KEY`, search runs lexical-only and upgrades itself once embeddings exist ([ADR-0003](./docs/adr/0003-search-degrades-to-lexical-only.md)). A `Makefile` wraps common tasks — `make help`.

## Your corpus (your Gmail newsletters)

The seed is a demo/test fixture. Recall's real content is **your own** subscribed TLDR
newsletters, read from **your own** Gmail (ADR-0004). The whole pull → ingest → embed
pipeline is one command:

```sh
cd backend
uv sync --group gmail                                   # one-time: the Gmail pull deps
uv run recall sync --lookback 1y                        # 3m | 1y | all (default 1y)
uv run recall sync --lookback 1y --exclude founders     # skip editions you don't want
```

First run opens a browser for a **read-only** Gmail OAuth consent (a Desktop-app client you
create once, kept at `~/.recall/` — never in the repo). Prefer no OAuth client? Back-fill from
a Google Takeout mbox instead: `uv run recall mbox-split ~/Downloads/takeout.mbox` then
`uv run recall sync`.

`sync` is idempotent (rerun-safe), resolves each tracking link at most once *ever*,
auto-creates editions/categories it hasn't seen, and skips sponsor blocks entirely. To keep
the Library **live**, opt into the server-side scheduler (`RECALL_SCHEDULER_ENABLED=true`) so
the API self-syncs on a cadence — see [SELF-HOSTING.md](./.claude/skills/develop-recall/SELF-HOSTING.md),
or just run the interactive **`setup-recall`** skill, which walks through the whole thing. Pipeline
details: spec §6 and [ADR-0001](./docs/adr/0001-canonical-content-with-appearances.md).

## Desktop installers

```sh
cd desktop
npm run dist        # macOS .dmg  -> desktop/release/
npm run dist:win    # Windows NSIS .exe (cross-builds on macOS)
```

Builds are unsigned and need zero secrets; `VITE_API_BASE_URL` is baked at build time (defaults to `http://localhost:8000` — bake the hosted API URL for a shareable build). Signing/notarization steps are documented in [desktop/README.md](./desktop/README.md).

## Testing & gates

```sh
cd backend && uv run ruff check . && uv run pytest     # pytest self-provisions a seeded
cd frontend && npm run typecheck && npm run lint \     # `recall_pytest` DB — your dev DB
  && npm run build && npm test -- --run                # (real corpus) is never touched
cd desktop && npm run build && npm test
cd mobile && npx tsc --noEmit && npx expo export       # type-checks + builds native + DOM bundles
```

CI runs the same gates against a fresh migrated + seeded Postgres service.

## Privacy note (analytics)

Product analytics (PostHog, spec §12.4) is **off** unless a key is set. When enabled, events are captured anonymously with no PII, the web demo shows a decline-by-default consent banner, and Do-Not-Track is honored. Raw per-user search text is acceptable for the single-user demo, but a multi-user product must aggregate/anonymize queries rather than store raw per-user text.

## Repository layout

```
backend/    Python / FastAPI / uv          (ingestion, embeddings, hybrid search, repositories)
frontend/   React + TypeScript + Vite      (shared by web demo, Electron renderer, and mobile shell)
desktop/    Electron main process          (in-app article browser, installers)
mobile/     Expo DOM-component shell       (web-src symlink -> frontend/src; native in-app browser)
infra/      Railway topology + deploy notes
docs/adr/   Decision records               (canonical content, per-issue read state, degraded search)
```

The portability seams are protocols with swappable implementations: `Embedder`/`Reranker` (cloud today, Qwen-ready), `IngestionSource` (your Gmail inbox; any other RFC822 source slots in via `ingestion/factory.py`), `AuthProvider` (stub today), and `Analytics` (no-op unless keyed).

## Reader accounts (everyone gets their own saved library)

The account icon in the top bar signs a reader up or in with an email + password. Signed in,
stars and read marks are yours alone; signed out, you browse as the shared guest, so a
public instance stays readable without an account. Set `RECALL_SIGNUP_CODE` to require an
invite code for *creating* accounts (signing in never needs it). There is no reset-by-email:
an operator runs `uv run recall set-password <email>`.

## Shareable URLs & the MCP server (hand articles to an agent)

**Every search and filter is a link.** The web app mirrors its state into the address bar:

```
/?view=search&q=github+repos+about+agents&type=repo&edition=ai&starred=1
/?view=library&category=tools
/?view=library&ids=<content-id>,<content-id>
```

**Hand specific articles to an agent.** Tick the checkboxes next to rows in Library / Search,
then **Copy for agent**: the paste leads with a `?ids=…` link plus a plain title/url list.

**A read-only MCP server speaks the same grammar** ([FastMCP](https://gofastmcp.com)). Tools:
`search_library`, `browse_library`, `get_articles`, `open_recall_url` (resolves any link
above), `list_filters`, and — locally only — `fetch_full_text`. Connect by URL when the API
runs with `RECALL_MCP_ENABLED=true`:

```sh
claude mcp add --transport http recall https://<api-host>/mcp
```

…or locally over stdio with `recall-mcp` (`uv sync --group mcp`). Then ask things like
*"search Recall for agent frameworks and summarize the top 10"* or paste a selection and say
*"compare these"*. Details: [`SELF-HOSTING.md` §7](./.claude/skills/develop-recall/SELF-HOSTING.md).

## Agent-native (AI-legible by design)

Recall is built to be picked up, extended, and **handed off** by AI coding agents ([Claude Code](https://claude.com/claude-code)) as much as by humans — the operator's context lives in the repo, not in someone's head. The agent-facing layer:

- **[CLAUDE.md](./CLAUDE.md)** — the entry point an agent reads first; it routes to everything below.
- **`.claude/skills/develop-recall/`** — the project skill: `SKILL.md` (hard invariants + per-package gates), [`SEAMS.md`](./.claude/skills/develop-recall/SEAMS.md) (the swappable seams), [`SELF-HOSTING.md`](./.claude/skills/develop-recall/SELF-HOSTING.md) (the step-by-step self-host playbook), and `TESTING.md`.
- **`.claude/skills/setup-recall/`** — the interactive setup skill a new self-hoster runs after cloning: secure Gmail wiring, initial import, cadence, secrets, and going live.
- **[CONTEXT.md](./CONTEXT.md)** — the authoritative domain glossary (use its terms exactly), alongside the decisions in **[docs/adr/](./docs/adr/)** and the workflow conventions in **[docs/agents/](./docs/agents/)**.

This is what makes self-hosting concrete: a third party — or their agent — can stand Recall up on their own infrastructure (their Gmail, their embedder, their PostHog) by following `SELF-HOSTING.md` or running the `setup-recall` skill, with no access to the original build context. The same docs let an agent dropped into the repo cold do day-to-day feature work without breaking the invariants.
