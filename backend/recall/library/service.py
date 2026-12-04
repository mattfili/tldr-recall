"""Library browse service — the ONE place a filtered Library page is assembled.

Shared by ``GET /library`` and the MCP tools so both surfaces apply the identical ADR-0001
filter model (dimensions AND, values within a dimension OR, edition/category are
has-appearance-in) and return the identical ``Page[Content]``. Repositories only — no ORM
here. Read-only (no commit).
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from recall.api.assemble import build_content
from recall.repositories import (
    AppearanceRepository,
    ContentRepository,
    UserContentStateRepository,
)
from recall.schemas import Content, Page


def browse(
    db: Session,
    *,
    user_id: uuid.UUID,
    types: list[str] | None = None,
    editions: list[str] | None = None,
    categories: list[str] | None = None,
    starred: bool = False,
    ids: list[uuid.UUID] | None = None,
    limit: int = 20,
    offset: int = 0,
) -> Page[Content]:
    rows, total = ContentRepository(db).list_library(
        user_id=user_id,
        types=types,
        editions=editions,
        categories=categories,
        starred=starred,
        ids=ids,
        limit=limit,
        offset=offset,
    )
    content_ids = [c.id for c in rows]
    provenance = AppearanceRepository(db).list_for_contents(content_ids)
    states = UserContentStateRepository(db).get_many(user_id=user_id, content_ids=content_ids)
    items = [build_content(c, provenance.get(c.id, []), states.get(c.id)) for c in rows]
    return Page[Content](items=items, total=total, limit=limit, offset=offset)
