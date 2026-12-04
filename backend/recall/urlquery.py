"""The Recall URL query grammar — ONE vocabulary shared by the web app's address bar, the
"copy for agent" paste, and the MCP ``open_recall_url`` tool.

    https://<web>/?view=search&q=agents&type=repo&type=paper&edition=ai&starred=1
    https://<web>/?view=library&category=tools
    https://<web>/?ids=<uuid>,<uuid>          # an explicit selection of Content

Params (mirrored in ``frontend/src/urlState.ts`` — change one, change both):

* ``view``     — ``editorial`` | ``library`` | ``search`` (optional; inferred when absent:
  ``q`` → search, any filter/ids → library, else editorial).
* ``q``        — the free-text search query.
* ``type`` / ``edition`` / ``category`` — repeatable filter values (same names as
  ``GET /library``); a comma-separated single value is accepted too.
* ``starred``  — ``1`` / ``true``.
* ``ids``      — comma-separated Content ids (repeatable ``id=`` is accepted too).

Pure functions, no I/O — safe to import anywhere.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, urlencode, urlsplit

VIEWS: tuple[str, ...] = ("editorial", "library", "search")
_TRUTHY = {"1", "true", "yes", "on"}
MAX_IDS = 100


@dataclass(frozen=True)
class RecallQuery:
    view: str = "editorial"
    q: str = ""
    types: list[str] = field(default_factory=list)
    editions: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    starred: bool = False
    ids: list[uuid.UUID] = field(default_factory=list)

    @property
    def has_filters(self) -> bool:
        return bool(self.types or self.editions or self.categories or self.starred)


def _multi(pairs: list[tuple[str, str]], *names: str) -> list[str]:
    """Repeatable and/or comma-separated values for any of ``names``, order-preserving, deduped."""
    out: list[str] = []
    for key, value in pairs:
        if key in names:
            for part in value.split(","):
                part = part.strip()
                if part and part not in out:
                    out.append(part)
    return out


def parse_recall_url(url_or_query: str) -> RecallQuery:
    """Parse a full Recall URL, a bare ``?query=string``, or a ``key=value&…`` string.

    Unknown params are ignored; malformed ids raise ``ValueError`` (a wrong id silently
    dropped would make an agent summarise the wrong set).
    """
    text = url_or_query.strip()
    if "://" in text or text.startswith(("/", "?")):
        query = urlsplit(text).query
    else:
        query = text
    pairs = parse_qsl(query, keep_blank_values=False)
    first = {k: v for k, v in reversed(pairs)}

    raw_ids = _multi(pairs, "ids", "id")
    if len(raw_ids) > MAX_IDS:
        raise ValueError(f"too many ids ({len(raw_ids)}; max {MAX_IDS})")
    try:
        ids = [uuid.UUID(i) for i in raw_ids]
    except ValueError as exc:
        raise ValueError(f"invalid Content id in URL: {exc}") from exc

    parsed = RecallQuery(
        q=first.get("q", "").strip(),
        types=_multi(pairs, "type", "types"),
        editions=_multi(pairs, "edition", "editions"),
        categories=_multi(pairs, "category", "categories"),
        starred=first.get("starred", "").lower() in _TRUTHY,
        ids=ids,
    )
    view = first.get("view", "").lower()
    if view not in VIEWS:
        if parsed.q:
            view = "search"
        elif parsed.ids or parsed.has_filters:
            view = "library"
        else:
            view = "editorial"
    return RecallQuery(**{**parsed.__dict__, "view": view})


def build_recall_url(base_url: str, query: RecallQuery) -> str:
    """Serialize ``query`` onto ``base_url`` — the inverse of :func:`parse_recall_url`."""
    pairs: list[tuple[str, str]] = []
    if query.view != "editorial":
        pairs.append(("view", query.view))
    if query.q:
        pairs.append(("q", query.q))
    pairs += [("type", t) for t in query.types]
    pairs += [("edition", e) for e in query.editions]
    pairs += [("category", c) for c in query.categories]
    if query.starred:
        pairs.append(("starred", "1"))
    base = base_url.rstrip("/") + "/"
    qs = urlencode(pairs)
    if query.ids:
        # Kept literal (commas unescaped) so the paste stays short and readable.
        qs = "&".join(filter(None, [qs, "ids=" + ",".join(str(i) for i in query.ids)]))
    return f"{base}?{qs}" if qs else base
