// Recall app root (#3 Editorial + #4 Library).
// Owns view + edition state, the Library filter state (+ filter panel open), wires persisted
// prefs (dark mode + density), and renders the recall.css design system. The app root carries
// className "rc app" (+" dark") so the .rc / .rc.dark CSS variables apply.

import { useCallback, useEffect, useMemo, useState } from "react";
import "./styles/recall.css";
import { analytics } from "./analytics";
import { useCategories, useEditions } from "./api/queries";
import { BrowserChrome } from "./components/BrowserChrome";
import { AuthProvider } from "./account";
import { ConsentBanner } from "./components/ConsentBanner";
import { EditorialView } from "./components/EditorialView";
import { LibraryView } from "./components/LibraryView";
import { SearchView } from "./components/SearchView";
import { TopBar } from "./components/TopBar";
import { platform } from "./platform";
import { SelectionBar, SelectionProvider } from "./selection";
import type { View } from "./components/TopBar";
import type { LibraryFilters, SearchFilters } from "./types";
import { readUrlState, shareBaseUrl, writeUrlState } from "./urlState";
import { useMobile } from "./useMobile";
import { usePrefs } from "./usePrefs";

const EMPTY_FILTERS: LibraryFilters = {
  types: [],
  editions: [],
  categories: [],
  starredOnly: false,
  ids: [],
};

type Dim = "types" | "editions" | "categories";

// The providers sit above the shell: one reader identity (guest or signed in) and one
// agent-selection set shared by every row and the floating SelectionBar.
export default function App() {
  return (
    <AuthProvider>
      <SelectionProvider>
        <AppShell />
      </SelectionProvider>
    </AuthProvider>
  );
}

function AppShell() {
  const { prefs, toggleDark, setEdition, setDensity } = usePrefs();
  // Static policy pages ship beside the web build (frontend/public/).
  const legalBase = shareBaseUrl();
  // The address bar seeds the INITIAL view / query / filters (urlState.ts); afterwards state
  // changes are mirrored back into it (see the effect below).
  const [initial] = useState(readUrlState);
  const [view, setView] = useState<View>(initial.view);
  const mob = useMobile();

  // Library filter state lives here (the prototype kept it in App context).
  const [filters, setFilters] = useState<LibraryFilters>({
    types: initial.types,
    editions: initial.editions,
    categories: initial.categories,
    starredOnly: initial.starred,
    ids: initial.ids,
  });
  const [filterOpen, setFilterOpen] = useState(false);

  // Unified-search box state (#7). The Library filters double as the search filters (the same
  // dimensions AND with the intent the backend detects from the query text).
  const [searchQuery, setSearchQuery] = useState(initial.q);
  const searchFilters: SearchFilters = useMemo(
    () => ({
      types: filters.types,
      editions: filters.editions,
      categories: filters.categories,
      starred: filters.starredOnly,
    }),
    [filters],
  );

  const editionsQuery = useEditions();
  const editionsData = editionsQuery.data;
  const editions = useMemo(() => editionsData ?? [], [editionsData]);
  const categoriesQuery = useCategories();
  const categoriesData = categoriesQuery.data;
  const categories = useMemo(() => categoriesData ?? [], [categoriesData]);

  const filterCount =
    filters.types.length +
    filters.editions.length +
    filters.categories.length +
    (filters.starredOnly ? 1 : 0) +
    ((filters.ids?.length ?? 0) > 0 ? 1 : 0);

  // Mirror view + query + filters into the address bar (replaceState — no history spam), so
  // any search/filter is a copyable link that the MCP `open_recall_url` tool can resolve.
  // The query only rides along on the Search view; an id selection only on the Library.
  useEffect(() => {
    writeUrlState({
      view,
      q: view === "search" ? searchQuery.trim() : "",
      types: filters.types,
      editions: filters.editions,
      categories: filters.categories,
      starred: filters.starredOnly,
      ids: view === "library" ? (filters.ids ?? []) : [],
    });
  }, [view, searchQuery, filters]);

  const go = (v: View) => {
    if (v !== view) analytics.capture("view_changed", { from: view, to: v });
    setView(v);
    window.scrollTo({ top: 0 });
  };

  const setEditionAndScroll = (key: string) => {
    analytics.capture("edition_selected", { edition_key: key, source: "editorial_rail" });
    setEdition(key);
    window.scrollTo({ top: 0 });
  };

  // Filter icon: open the FilterPanel; if not already on Library, switch to it too
  // (preserves the old "filter routes to library" behavior AND opens the panel).
  const onToggleFilter = useCallback(() => {
    const opening = !filterOpen;
    if (opening && view !== "library") {
      analytics.capture("view_changed", { from: view, to: "library" });
      setView("library");
      window.scrollTo({ top: 0 });
    }
    setFilterOpen(opening);
  }, [filterOpen, view]);

  const toggleFilterVal = useCallback(
    (dim: Dim, val: string) => {
      const cur = filters[dim];
      const turningOn = !cur.includes(val);
      const nextDim = turningOn ? [...cur, val] : cur.filter((v) => v !== val);
      const nextFilters = { ...filters, [dim]: nextDim };
      setFilters(nextFilters);
      const activeCount =
        nextFilters.types.length +
        nextFilters.editions.length +
        nextFilters.categories.length +
        (nextFilters.starredOnly ? 1 : 0);
      analytics.capture("filter_applied", {
        dim,
        value: val,
        state: turningOn ? "on" : "off",
        active_count: activeCount,
      });
    },
    [filters],
  );

  const toggleStarredOnly = useCallback(
    () => setFilters((f) => ({ ...f, starredOnly: !f.starredOnly })),
    [],
  );

  const clearFilters = useCallback(() => setFilters(EMPTY_FILTERS), []);
  const clearIds = useCallback(() => setFilters((f) => ({ ...f, ids: [] })), []);

  // "View selection": show exactly the ticked articles as their own Library view (the same
  // `?ids=` link the agent paste carries).
  const openSelection = useCallback(
    (ids: string[]) => {
      if (view !== "library") analytics.capture("view_changed", { from: view, to: "library" });
      setFilters({ ...EMPTY_FILTERS, ids });
      setView("library");
      window.scrollTo({ top: 0 });
    },
    [view],
  );

  const filterPanelProps = useMemo(
    () => ({
      editions,
      categories,
      filters,
      onToggleVal: toggleFilterVal,
      onToggleStarred: toggleStarredOnly,
      onClear: clearFilters,
    }),
    [editions, categories, filters, toggleFilterVal, toggleStarredOnly, clearFilters],
  );

  return (
    <div
      className={"rc app" + (prefs.dark ? " dark" : "")}
      style={{ minHeight: "100vh", background: "var(--paper)" }}
    >
      {/* Desktop in-app browser chrome (#25) — renders null on web / when closed. */}
      <BrowserChrome />
      <TopBar
        view={view}
        onGo={go}
        dark={prefs.dark}
        onToggleDark={toggleDark}
        filterOpen={filterOpen}
        onToggleFilter={onToggleFilter}
        filterCount={filterCount}
        filterPanelProps={filterPanelProps}
        mob={mob}
      />
      <main>
        {view === "editorial" &&
          (editions.length > 0 ? (
            <EditorialView
              editions={editions}
              edition={prefs.edition}
              onSetEdition={setEditionAndScroll}
              mob={mob}
            />
          ) : editionsQuery.isError ? (
            <div style={{ maxWidth: 1180, margin: "0 auto", padding: "60px 28px", color: "var(--ink-3)" }}>
              Could not reach the backend. Is the API running?
            </div>
          ) : (
            <div style={{ maxWidth: 1180, margin: "0 auto", padding: "60px 28px", color: "var(--ink-4)" }}>
              <span className="rc-spin" style={{ marginRight: 10 }} />
              Loading editions…
            </div>
          ))}
        {view === "library" && (
          <LibraryView
            filters={filters}
            density={prefs.density}
            onSetDensity={setDensity}
            onToggleStarred={toggleStarredOnly}
            onClearFilters={clearFilters}
            onClearIds={clearIds}
            filterCount={filterCount}
            mob={mob}
          />
        )}
        {view === "search" && (
          <SearchView
            query={searchQuery}
            onSetQuery={setSearchQuery}
            filters={searchFilters}
            onToggleStarred={toggleStarredOnly}
            mob={mob}
          />
        )}
      </main>
      {/* Web demo note (spec §10.5): the in-app reader is the desktop differentiator. */}
      {!platform.isDesktop && (
        <div
          style={{
            textAlign: "center",
            padding: "18px 28px 26px",
            fontSize: 12,
            color: "var(--ink-4)",
          }}
        >
          Links open in a new tab on the web — the in-app reader is a desktop feature.
          <div style={{ marginTop: 6 }}>
            <a href={`${legalBase}privacy.html`} style={{ color: "inherit" }}>
              Privacy
            </a>
            {" · "}
            <a href={`${legalBase}terms.html`} style={{ color: "inherit" }}>
              Terms
            </a>
          </div>
        </div>
      )}
      {/* Analytics consent (#24) — only exists when a PostHog key is configured. */}
      <ConsentBanner />
      {/* Agent hand-off: appears once any Library/Search row is ticked. */}
      <SelectionBar onOpenSelection={openSelection} mob={mob} />
    </div>
  );
}
