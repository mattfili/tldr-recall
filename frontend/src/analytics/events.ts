// Typed analytics event taxonomy (spec §12.4 — "define once, typed"; issue #24).
// The five core events (grilled 2026-06-10 + article_shared #39) plus navigation &
// engagement depth: view_changed / edition_selected / issue_read / filter_applied /
// consent_choice. "Engagement" here is analytics-only by definition (CONTEXT.md, ADR-0002)
// — nothing in this module ever feeds user-facing state.
//
// Privacy contract (spec §12.4): properties carry NO PII — content ids, types, domains,
// edition/category keys, and (for the single-user demo) raw query text only.

/** Which surface an article was opened / starred / shared from. */
export type SourceView = "editorial" | "library" | "search";

/**
 * The events and their exact property shapes. A `type` (not `interface`) so each
 * payload is assignable to `Record<string, unknown>` at the sink boundary.
 */
export type AnalyticsEvents = {
  /** A search ran and its first page of results came back. */
  search_performed: {
    query: string;
    result_count: number;
    detected_types: string[];
    had_results: boolean;
    /** Whether the "starred only" filter was active for this search. */
    starred_only: boolean;
  };
  /** A search result was clicked. `rank` is the 0-based position in the results list. */
  result_open: {
    content_id: string;
    rank: number;
    query: string;
  };
  /** An article link was opened (any surface). edition/category are the PRIMARY appearance's. */
  article_open: {
    content_id: string;
    content_type: string;
    domain: string;
    edition: string;
    category: string | null;
    source_view: SourceView;
  };
  /** The Save/Star was toggled. `source_view` is the surface the star was clicked on. */
  save_toggled: {
    content_id: string;
    content_type: string;
    state: "on" | "off";
    source_view: SourceView;
  };
  /**
   * An article was shared via the share popover (#39). edition/category are the
   * PRIMARY appearance's; `target` is the share affordance used (iMessage/Slack
   */
  article_shared: {
    content_id: string;
    content_type: string;
    domain: string;
    edition: string;
    category: string | null;
    source_view: SourceView;
    target: "copy_link" | "email";
  };
  /**
   * The active view changed. This SPA has no client-side routes (state-based views), so
   * this is the navigation signal — there is no `$pageview`. Fired on every real transition.
   */
  view_changed: {
    from: SourceView;
    to: SourceView;
  };
  /** An edition was selected (the Editorial rail). `source` is the affordance used. */
  edition_selected: {
    edition_key: string;
    source: string;
  };
  /** An Issue was viewed (mark-on-view, ADR-0002 — read state is per-Issue). */
  issue_read: {
    issue_id: string;
    edition: string;
  };
  /** A Library/Search filter facet was toggled. `active_count` is the total after the toggle. */
  filter_applied: {
    dim: "types" | "editions" | "categories";
    value: string;
    state: "on" | "off";
    active_count: number;
  };
  /**
   * The consent banner choice. NOTE: only "accepted" is ever captured — after a "declined"
   * choice the sink stays a no-op, so by the privacy contract there is no path to send it
   * (decline is deliberately untracked). The union documents the conceptual event.
   */
  consent_choice: {
    decision: "accepted" | "declined";
  };
};

export type AnalyticsEventName = keyof AnalyticsEvents;

/** The typed seam every call site programs against (never a vendor SDK). */
export interface Analytics {
  capture<E extends AnalyticsEventName>(event: E, props: AnalyticsEvents[E]): void;
}

/**
 * The untyped transport implementations provide (no-op, buffering, posthog). The typed
 * `Analytics` facade narrows on top of this; implementations only need name + bag.
 */
export interface AnalyticsSink {
  capture(event: AnalyticsEventName, props: Record<string, unknown>): void;
}
