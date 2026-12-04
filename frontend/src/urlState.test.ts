// @vitest-environment jsdom
//
// The shared URL grammar — kept in lockstep with backend/tests/test_urlquery.py.

import { afterEach, describe, expect, it } from "vitest";
import {
  buildAgentPaste,
  buildQueryString,
  buildShareUrl,
  EMPTY_URL_STATE,
  parseUrlState,
  readUrlState,
  selectionUrl,
  writeUrlState,
} from "./urlState";
import type { UrlState } from "./urlState";

const A = "11111111-1111-1111-1111-111111111111";
const B = "22222222-2222-2222-2222-222222222222";

afterEach(() => window.history.replaceState(null, "", "/"));

describe("parseUrlState", () => {
  it("reads view, query and repeatable filters", () => {
    const s = parseUrlState("?view=search&q=llm+agents&type=repo&type=paper&edition=ai&starred=1");
    expect(s).toEqual({
      view: "search",
      q: "llm agents",
      types: ["repo", "paper"],
      editions: ["ai"],
      categories: [],
      starred: true,
      ids: [],
    });
  });

  it("infers the view when absent or invalid", () => {
    expect(parseUrlState("?q=agents").view).toBe("search");
    expect(parseUrlState("?category=tools").view).toBe("library");
    expect(parseUrlState(`?ids=${A}`).view).toBe("library");
    expect(parseUrlState("").view).toBe("editorial");
    expect(parseUrlState("?view=nonsense&q=x").view).toBe("search");
  });

  it("accepts comma lists and repeated ids, deduped in order, dropping malformed ids", () => {
    expect(parseUrlState(`?ids=${B},${A},nope&id=${B}`).ids).toEqual([B, A]);
    expect(parseUrlState("edition=ai,dev").editions).toEqual(["ai", "dev"]);
  });
});

describe("buildQueryString", () => {
  const cases: UrlState[] = [
    EMPTY_URL_STATE,
    { ...EMPTY_URL_STATE, view: "search", q: "c++ & rust: what's new?", types: ["repo"], starred: true },
    { ...EMPTY_URL_STATE, view: "library", editions: ["ai", "dev"], categories: ["tools"] },
    { ...EMPTY_URL_STATE, view: "library", ids: [A, B] },
  ];
  it.each(cases)("round-trips through parseUrlState (%#)", (state) => {
    expect(parseUrlState(buildQueryString(state))).toEqual(state);
  });

  it("is empty for the default state and keeps ids readable", () => {
    expect(buildQueryString(EMPTY_URL_STATE)).toBe("");
    expect(selectionUrl([A, B], "https://recall.example/")).toBe(
      `https://recall.example/?view=library&ids=${A},${B}`,
    );
  });
});

describe("address bar sync", () => {
  it("writeUrlState mirrors state without adding history entries; readUrlState restores it", () => {
    const before = window.history.length;
    const state: UrlState = { ...EMPTY_URL_STATE, view: "search", q: "agents", types: ["repo"] };
    writeUrlState(state);
    expect(window.location.search).toBe("?view=search&q=agents&type=repo");
    expect(window.history.length).toBe(before);
    expect(readUrlState()).toEqual(state);

    writeUrlState(EMPTY_URL_STATE);
    expect(window.location.search).toBe("");
  });

  it("buildShareUrl uses the given base", () => {
    expect(buildShareUrl({ ...EMPTY_URL_STATE, view: "library" }, "https://x.test/")).toBe(
      "https://x.test/?view=library",
    );
  });
});

describe("buildAgentPaste", () => {
  it("leads with the selection link the MCP tool resolves, then a plain title/url list", () => {
    const paste = buildAgentPaste(
      [
        { id: A, title: "First", url: "https://a.test/1" },
        { id: B, title: "Second", url: "https://b.test/2" },
      ],
      "https://recall.example/",
    );
    const lines = paste.split("\n");
    expect(lines[0]).toBe("Recall selection — 2 articles");
    expect(lines[1]).toBe(`https://recall.example/?view=library&ids=${A},${B}`);
    expect(paste).toContain("1. First — https://a.test/1");
    expect(paste).toContain("2. Second — https://b.test/2");
    expect(paste).toContain("open_recall_url");
  });
});
