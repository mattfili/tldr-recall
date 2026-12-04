# Your Gmail is the first-class ingestion source

## Context

The original spec (Recall-Build-Spec.md §1, §6) framed Gmail ingestion as a **temporary
ETL** — "disposable plumbing" whose whole purpose was to be swapped for a first-party
TLDR-provided REST feed (`TLDRRestSource` / `tldr_rest`) once one existed. That framing
shaped the config enum (`RECALL_INGEST_SOURCE=gmail_export | gmail | tldr_rest`), the
docstrings ("the v1 IngestionSource", "concrete sources land in #4"), and the handoff
narrative (MIGRATION.md: "flip Recall onto a first-party content API").

That first-party feed never existed and is not something a self-hoster can obtain: Recall
is being shared so **friends can run it on their own infrastructure**, reading *their own*
subscribed TLDR newsletters out of *their own* Gmail. There is no TLDR API to migrate to.
Meanwhile `tldr_rest` was pure aspiration — no source file, and `RECALL_INGEST_SOURCE` was
never even read (both call sites hardcoded `GmailExportSource()`).

## Decision

**Gmail-via-your-own-inbox is Recall's permanent, first-class ingestion source.** The
`IngestionSource` seam stays open — it is genuinely useful — but its purpose is portability
across *RFC822 providers you control* (Gmail today; another mail host or an archive by
adding one class), **not** a migration path to a first-party content API. The `tldr_rest`
source is removed as a goal.

`RECALL_INGEST_SOURCE` is now actually read, through `backend/recall/ingestion/factory.py`
(mirroring `embeddings/factory.py`), which dispatches `gmail_export` / `gmail` →
`GmailExportSource`. The pipeline and CLI ask the factory for a source instead of
constructing a concrete class.

## Considered Options

- **Keep the "temporary ETL → first-party REST" framing (rejected).** It describes a
  handoff that cannot happen for a self-hoster and mislabels the one source that actually
  works as disposable. It also left a documented seam (`RECALL_INGEST_SOURCE`) wired to
  nothing.
- **Remove the `IngestionSource` seam entirely and hardcode Gmail (rejected).** The seam is
  cheap and real value remains: another RFC822 source (a different mail provider, a Takeout
  archive) is one new class plus one factory branch, with nothing downstream changing.

## Consequences

- The downstream pipeline stays exactly source-agnostic (parser / resolve / classify /
  pipeline unchanged); this ADR is about *framing and wiring*, not the ingest algorithm.
- Docs are reframed from "migrate to your own backend / first-party content API" to
  "self-host this as a third-party player" (README, SEAMS.md, CONTEXT.md, `.env.example`,
  config.py, and `.claude/skills/develop-recall/SELF-HOSTING.md`, renamed from MIGRATION.md).
- `Recall-Build-Spec.md` is retained as a historical record; where it conflicts with this
  ADR (the temporary-ETL/`tldr_rest` framing, and mobile-as-a-non-goal), **this ADR and
  CONTEXT.md govern** (precedence: CONTEXT.md + ADRs > spec).
- Making the source live on a schedule — and where the Gmail credentials then live — is
  ADR-0005.
