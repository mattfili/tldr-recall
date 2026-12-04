// The Recall URL query grammar — ONE vocabulary shared by the address bar, the "Copy for
// agent" paste, and the MCP `open_recall_url` tool. Mirrors backend/recall/urlquery.py —
// change one, change both.
//
//   ?view=search&q=agents&type=repo&type=paper&edition=ai&starred=1
//   ?view=library&category=tools
//   ?view=library&ids=<uuid>,<uuid>
//
// `view` is inferred when absent (q -> search, any filter/ids -> library, else editorial).
// type/edition/category are repeatable (a comma-separated value is accepted too); `ids` is a
// comma list (repeatable `id=` accepted). Presentation prefs (dark, density, edition rail)
// are NOT here — they stay in localStorage (usePrefs).
//
// The URL is kept in sync with history.replaceState (no history entries per keystroke/toggle);
// loading a URL restores the state. All window access is guarded: the desktop shell is
// file-served and the mobile DOM shell has an opaque origin.

import { env } from "./env";
import type { Content } from "./types";

export type UrlView = "editorial" | "library" | "search";

export interface UrlState {
  view: UrlView;
  q: string;
  types: string[];
  editions: string[];
  categories: string[];
  starred: boolean;
  ids: string[];
}

export const EMPTY_URL_STATE: UrlState = {
  view: "editorial",
  q: "",
  types: [],
  editions: [],
  categories: [],
  starred: false,
  ids: [],
};

const VIEWS: UrlView[] = ["editorial", "library", "search"];
const TRUTHY = new Set(["1", "true", "yes", "on"]);
const UUID_RE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
/** Matches the backend cap (recall/urlquery.py MAX_IDS). */
export const MAX_IDS = 100;

function multi(params: URLSearchParams, ...names: string[]): string[] {
  const out: string[] = [];
  for (const name of names) {
    for (const value of params.getAll(name)) {
      for (const part of value.split(",")) {
        const v = part.trim();
        if (v && !out.includes(v)) out.push(v);
      }
    }
  }
  return out;
}

/** Parse a query string (with or without the leading "?"). Unknown params are ignored. */
export function parseUrlState(search: string): UrlState {
  const params = new URLSearchParams(
    search.startsWith("?") ? search.slice(1) : search,
  );
  const q = (params.get("q") ?? "").trim();
  const types = multi(params, "type", "types");
  const editions = multi(params, "edition", "editions");
  const categories = multi(params, "category", "categories");
  const starred = TRUTHY.has((params.get("starred") ?? "").toLowerCase());
  // Malformed ids are dropped here (the API would 422 the whole page); the MCP tool is strict.
  const ids = multi(params, "ids", "id")
    .filter((id) => UUID_RE.test(id))
    .slice(0, MAX_IDS);

  const rawView = (params.get("view") ?? "").toLowerCase() as UrlView;
  const hasFilters =
    types.length + editions.length + categories.length > 0 || starred;
  const view: UrlView = VIEWS.includes(rawView)
    ? rawView
    : q
      ? "search"
      : ids.length > 0 || hasFilters
        ? "library"
        : "editorial";
  return { view, q, types, editions, categories, starred, ids };
}

/** Serialize to a query string WITHOUT the leading "?" ("" for the default state). */
export function buildQueryString(state: UrlState): string {
  const params = new URLSearchParams();
  if (state.view !== "editorial") params.set("view", state.view);
  if (state.q) params.set("q", state.q);
  for (const v of state.types) params.append("type", v);
  for (const v of state.editions) params.append("edition", v);
  for (const v of state.categories) params.append("category", v);
  if (state.starred) params.set("starred", "1");
  let qs = params.toString();
  // ids stay literal (commas unescaped) so the paste is short and readable.
  if (state.ids.length > 0)
    qs = [qs, "ids=" + state.ids.join(",")].filter(Boolean).join("&");
  return qs;
}

/** The state encoded in the current address bar (default state when unavailable). */
export function readUrlState(): UrlState {
  try {
    return parseUrlState(window.location.search);
  } catch {
    return EMPTY_URL_STATE;
  }
}

/** Reflect `state` in the address bar without adding a history entry. Best-effort. */
export function writeUrlState(state: UrlState): void {
  try {
    const qs = buildQueryString(state);
    const next =
      window.location.pathname + (qs ? `?${qs}` : "") + window.location.hash;
    const current =
      window.location.pathname + window.location.search + window.location.hash;
    if (next !== current)
      window.history.replaceState(window.history.state, "", next);
  } catch {
    // file:// / opaque origins can reject replaceState — the app works without URL sync.
  }
}

/** Base for shareable links: the configured web URL, else this page's own http(s) origin. */
export function shareBaseUrl(): string {
  if (env.publicWebUrl) return env.publicWebUrl.replace(/\/+$/, "") + "/";
  try {
    if (/^https?:$/.test(window.location.protocol)) {
      return window.location.origin + window.location.pathname;
    }
  } catch {
    // fall through
  }
  return "/";
}

/** A full shareable URL for `state`. */
export function buildShareUrl(
  state: UrlState,
  base: string = shareBaseUrl(),
): string {
  const qs = buildQueryString(state);
  return qs ? `${base}?${qs}` : base;
}

/** The link an explicit selection of Content travels as. */
export function selectionUrl(ids: string[], base?: string): string {
  return buildShareUrl({ ...EMPTY_URL_STATE, view: "library", ids }, base);
}

/**
 * The "Copy for agent" paste: the selection link (which the Recall MCP tool `open_recall_url`
 * resolves) plus a plain title/url list, so an agent WITHOUT the MCP server still has
 * something to work with.
 */
export function buildAgentPaste(
  items: Pick<Content, "id" | "title" | "url">[],
  base?: string,
): string {
  const n = items.length;
  const lines = [
    `Recall selection — ${n} article${n === 1 ? "" : "s"}`,
    selectionUrl(
      items.map((it) => it.id),
      base,
    ),
    "",
    ...items.map((it, i) => `${i + 1}. ${it.title} — ${it.url}`),
    "",
    "With the Recall MCP server connected, pass the link above to `open_recall_url` to load these articles (summaries, tags, editions).",
  ];
  return lines.join("\n");
}
