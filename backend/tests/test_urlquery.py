"""The shared Recall URL grammar (web address bar ⇄ agent paste ⇄ MCP open_recall_url)."""

from __future__ import annotations

import uuid

import pytest

from recall.urlquery import RecallQuery, build_recall_url, parse_recall_url

A = uuid.UUID("11111111-1111-1111-1111-111111111111")
B = uuid.UUID("22222222-2222-2222-2222-222222222222")
BASE = "https://recall.example"


def test_parse_full_search_url() -> None:
    q = parse_recall_url(
        f"{BASE}/?view=search&q=llm+agents&type=repo&type=paper&edition=ai&starred=1"
    )
    assert (q.view, q.q) == ("search", "llm agents")
    assert q.types == ["repo", "paper"] and q.editions == ["ai"] and q.starred is True


def test_view_is_inferred_when_absent() -> None:
    assert parse_recall_url("?q=agents").view == "search"
    assert parse_recall_url("?category=tools").view == "library"
    assert parse_recall_url(f"?ids={A}").view == "library"
    assert parse_recall_url(BASE).view == "editorial"
    assert parse_recall_url("?view=nonsense&q=x").view == "search"


def test_ids_accept_commas_and_repeats_dedupe_and_keep_order() -> None:
    q = parse_recall_url(f"?ids={B},{A}&id={B}")
    assert q.ids == [B, A]


def test_bare_query_string_and_comma_values() -> None:
    q = parse_recall_url("edition=ai,dev&type=repo")
    assert q.editions == ["ai", "dev"] and q.types == ["repo"]


def test_malformed_and_excess_ids_raise() -> None:
    with pytest.raises(ValueError, match="invalid Content id"):
        parse_recall_url("?ids=nope")
    with pytest.raises(ValueError, match="too many ids"):
        parse_recall_url("?ids=" + ",".join(str(uuid.uuid4()) for _ in range(101)))


@pytest.mark.parametrize(
    "query",
    [
        RecallQuery(),
        RecallQuery(view="search", q="c++ & rust: what's new?", types=["repo"], starred=True),
        RecallQuery(view="library", editions=["ai", "dev"], categories=["tools"]),
        RecallQuery(view="library", ids=[A, B]),
    ],
)
def test_build_then_parse_round_trips(query: RecallQuery) -> None:
    assert parse_recall_url(build_recall_url(BASE, query)) == query


def test_build_keeps_ids_readable_and_base_clean() -> None:
    assert build_recall_url(BASE + "/", RecallQuery()) == BASE + "/"
    assert build_recall_url(BASE, RecallQuery(view="library", ids=[A, B])).endswith(f"ids={A},{B}")
