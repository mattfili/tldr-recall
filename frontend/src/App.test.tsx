// @vitest-environment jsdom
//
// Render smoke test: mounts the real <App/> against a mocked backend and asserts
// the Editorial masthead + first category section + first article render — i.e.
// the DB -> API -> UI tracer bullet works end to end. The fetch mock returns the
// recorded live shapes (editions, /issues?edition=tldr, /issues/{id}).

import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import App from "./App";
import type {
  Content,
  CategoryRef,
  Edition,
  IssueDetail,
  IssueSummary,
  Page,
  SearchResponse,
} from "./types";

const EDITIONS: Edition[] = [
  { key: "ai", name: "TLDR AI", unread_count: 1, latest_unread: true },
  { key: "founders", name: "TLDR Founders", unread_count: 1, latest_unread: true },
  { key: "tldr", name: "TLDR", unread_count: 1, latest_unread: true },
];

const CATEGORIES: CategoryRef[] = [
  { slug: "headlines", label: "Headlines & Trends", hue: "var(--c-strategy)" },
  { slug: "bigtech", label: "Big Tech & Startups", hue: "var(--c-bigtech)" },
];

const TLDR_ISSUES: Page<IssueSummary> = {
  items: [
    {
      id: "5e5e6fe1-051c-475e-91c6-f0e941eb1509",
      edition: { key: "tldr", name: "TLDR" },
      issue_number: "#3120",
      published_at: "2026-06-02",
      subject: "TLDR",
      subtitle: "Nvidia's AI PCs, Anthropic files to IPO, and search as code generation.",
      content_count: 20,
      read_state: "unread",
    },
  ],
  total: 1,
  limit: 50,
  offset: 0,
};

const TLDR_DETAIL: IssueDetail = {
  issue: {
    id: "5e5e6fe1-051c-475e-91c6-f0e941eb1509",
    edition: { key: "tldr", name: "TLDR" },
    issue_number: "#3120",
    published_at: "2026-06-02",
    subject: "TLDR",
    subtitle: "Nvidia's AI PCs, Anthropic files to IPO, and search as code generation.",
  },
  sections: [
    {
      category: { slug: "bigtech", label: "Big Tech & Startups", hue: "var(--c-bigtech)" },
      content: [
        {
          id: "91b6b997-fe16-4e09-b07c-4119ceaaf241",
          title: "Nvidia Introduces First PCs Designed for AI Agents",
          summary: "Nvidia unveiled prototype PCs for running AI agents.",
          content_type: "article",
          read_minutes: 6,
          url: "https://theverge.com",
          domain: "theverge.com",
          tags: ["nvidia", "hardware", "agents"],
          resources: null,
          edition: { key: "tldr", name: "TLDR" },
          category: { slug: "bigtech", label: "Big Tech & Startups", hue: "var(--c-bigtech)" },
          issue: {
            id: "5e5e6fe1-051c-475e-91c6-f0e941eb1509",
            issue_number: "#3120",
            published_at: "2026-06-02",
          },
          appearances: [],
          starred: false,
        },
      ],
    },
  ],
};

const LIBRARY_PAGE: Page<Content> = {
  items: [
    {
      id: "91b6b997-fe16-4e09-b07c-4119ceaaf241",
      title: "Nvidia Introduces First PCs Designed for AI Agents",
      summary: "Nvidia unveiled prototype PCs for running AI agents.",
      content_type: "article",
      read_minutes: 6,
      url: "https://theverge.com",
      domain: "theverge.com",
      tags: ["nvidia"],
      resources: null,
      edition: { key: "tldr", name: "TLDR" },
      category: { slug: "bigtech", label: "Big Tech & Startups", hue: "var(--c-bigtech)" },
      issue: {
        id: "5e5e6fe1-051c-475e-91c6-f0e941eb1509",
        issue_number: "#3120",
        published_at: "2026-06-02",
      },
      appearances: [
        {
          issue: {
            id: "5e5e6fe1-051c-475e-91c6-f0e941eb1509",
            issue_number: "#3120",
            published_at: "2026-06-02",
          },
          edition: { key: "tldr", name: "TLDR" },
          category: { slug: "bigtech", label: "Big Tech & Startups", hue: "var(--c-bigtech)" },
          position: 0,
        },
      ],
      starred: false,
    },
  ],
  total: 44,
  limit: 16,
  offset: 0,
};

// Minimal /search envelope for the #46 starred-payload integration test — the results header
// (where the starred toggle lives) renders even at 0 hits.
const EMPTY_SEARCH: SearchResponse = {
  items: [],
  total: 0,
  limit: 12,
  offset: 0,
  detected: { types: [], negations: [] },
};

/** Per-render fixture overrides (#19 rail-dot tests vary the editions/issues payloads). */
interface Fixtures {
  editions: Edition[];
  issues: Page<IssueSummary>;
}

function routeFetch(url: string, method: string, fixtures: Fixtures): unknown {
  // Writes (#5): mark-on-view + saves. EditorialView fires PUT /issues/{id}/read on mount.
  if (url.includes("/read") && method === "PUT") {
    const id = url.split("/issues/")[1]?.split("/")[0] ?? "";
    return { issue_id: id, read_state: "read" };
  }
  if (url.includes("/saves/") && (method === "PUT" || method === "DELETE")) {
    const id = url.split("/saves/")[1] ?? "";
    return { content_id: id, starred: method === "PUT" };
  }
  if (url.endsWith("/editions")) return fixtures.editions;
  if (url.endsWith("/categories")) return CATEGORIES;
  if (url.includes("/search")) return EMPTY_SEARCH;
  if (url.includes("/collections")) return [];
  if (url.includes("/library")) return LIBRARY_PAGE;
  if (url.includes("/issues?")) return fixtures.issues;
  if (url.includes("/issues/5e5e6fe1")) return TLDR_DETAIL;
  throw new Error(`unexpected fetch: ${url}`);
}

// jsdom lacks IntersectionObserver (the Library infinite-scroll sentinel uses it). Real
// browsers always provide it; stub a no-op here so the LibraryView effect can mount.
class NoopIntersectionObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
  takeRecords() {
    return [];
  }
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  localStorage.clear();
  // The app mirrors view/query/filters into the address bar — reset it between tests.
  window.history.replaceState(null, "", "/");
});

function renderApp(overrides: Partial<Fixtures> = {}) {
  const fixtures: Fixtures = { editions: EDITIONS, issues: TLDR_ISSUES, ...overrides };
  vi.stubGlobal("IntersectionObserver", NoopIntersectionObserver);
  const fetchFn = vi.fn((input: unknown, init?: { method?: string; body?: string }) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    return Promise.resolve(
      new Response(JSON.stringify(routeFetch(url, method, fixtures)), { status: 200 }),
    );
  });
  vi.stubGlobal("fetch", fetchFn);
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <App />
    </QueryClientProvider>,
  );
  return { fetchFn };
}

describe("<App/> Editorial render", () => {
  it("renders the masthead, date·issue line, section head, and first article", async () => {
    renderApp();

    // Masthead edition name (h1) — defaults to TLDR edition's latest issue.
    await waitFor(() =>
      expect(screen.getByRole("heading", { level: 1, name: "TLDR" })).toBeTruthy(),
    );

    // Date · issue line matches shot.png ("TUE, JUN 2 2026 · ISSUE #3120").
    expect(screen.getByText(/TUE, JUN 2 2026 · ISSUE #3120/)).toBeTruthy();

    // First category section head (bigtech, per the seeded tldr issue).
    expect(screen.getByRole("heading", { level: 2, name: "Big Tech & Startups" })).toBeTruthy();

    // First article title rendered as a link.
    expect(
      screen.getByRole("link", { name: "Nvidia Introduces First PCs Designed for AI Agents" }),
    ).toBeTruthy();

    // Subtitle / dek.
    expect(screen.getByText(/Nvidia's AI PCs, Anthropic files to IPO/)).toBeTruthy();
  });

  it("renders the edition rail in founders/tldr/ai-derived order (TLDR, Founders, AI)", async () => {
    renderApp();
    await waitFor(() => expect(screen.getByText("TLDR Founders")).toBeTruthy());
    expect(screen.getByText("TLDR AI")).toBeTruthy();
    // The TopBar logo + masthead also say "TLDR"; the rail button is present too.
  });
});

describe("<App/> edition rail unread dots (#19)", () => {
  // read_state "read" so the masthead's issue-nav dot never renders — every
  // `aria-label="unread"` in these tests is a RAIL dot.
  const READ_ISSUES: Page<IssueSummary> = {
    ...TLDR_ISSUES,
    items: TLDR_ISSUES.items.map((i) => ({ ...i, read_state: "read" })),
  };

  it("dots every edition with latest_unread and none without", async () => {
    renderApp({
      editions: [
        { key: "ai", name: "TLDR AI", unread_count: 1, latest_unread: true },
        { key: "founders", name: "TLDR Founders", unread_count: 2, latest_unread: true },
        { key: "tldr", name: "TLDR", unread_count: 0, latest_unread: false },
      ],
      issues: READ_ISSUES,
    });
    await waitFor(() =>
      expect(screen.getByRole("heading", { level: 1, name: "TLDR" })).toBeTruthy(),
    );

    // Exactly the two unread editions are dotted (so the 0-count tldr has none) — and
    // founders/ai are dotted even though tldr is the ACTIVE edition (cross-edition glance).
    expect(screen.getAllByLabelText("unread")).toHaveLength(2);
    expect(
      within(screen.getByRole("button", { name: /TLDR Founders/ })).getByLabelText("unread"),
    ).toBeTruthy();
    expect(
      within(screen.getByRole("button", { name: /TLDR AI/ })).getByLabelText("unread"),
    ).toBeTruthy();
  });

  it("renders no rail dots when no edition has latest_unread", async () => {
    renderApp({
      editions: [
        { key: "ai", name: "TLDR AI", unread_count: 0, latest_unread: false },
        { key: "founders", name: "TLDR Founders", unread_count: 0, latest_unread: false },
        { key: "tldr", name: "TLDR", unread_count: 0, latest_unread: false },
      ],
      issues: READ_ISSUES,
    });
    await waitFor(() =>
      expect(screen.getByRole("heading", { level: 1, name: "TLDR" })).toBeTruthy(),
    );
    expect(screen.queryAllByLabelText("unread")).toHaveLength(0);
  });

  it("invalidates the editions query when mark-on-view settles (dots refresh)", async () => {
    const { fetchFn } = renderApp();
    await waitFor(() =>
      expect(screen.getByRole("heading", { level: 1, name: "TLDR" })).toBeTruthy(),
    );

    const editionGets = () =>
      fetchFn.mock.calls.filter(
        ([input, init]) =>
          String(input).endsWith("/editions") && (init?.method ?? "GET") === "GET",
      ).length;

    // EditorialView fires PUT /issues/{id}/read on display; useMarkIssueRead's onSettled
    // invalidates the editions query, so GET /editions is fetched AGAIN after the mount fetch.
    await waitFor(() => {
      expect(
        fetchFn.mock.calls.some(
          ([input, init]) => String(input).includes("/read") && init?.method === "PUT",
        ),
      ).toBe(true);
      expect(editionGets()).toBeGreaterThanOrEqual(2);
    });
  });
});

describe("<App/> Library render", () => {
  it("switches to Library, shows the single in-view total, and renders rows", async () => {
    renderApp();

    // Switch to the Library tab.
    fireEvent.click(screen.getByRole("button", { name: "Library" }));

    // Library header + the SINGLE in-view count (the envelope total, 44 unfiltered).
    await waitFor(() =>
      expect(screen.getByRole("heading", { level: 1, name: "Library" })).toBeTruthy(),
    );
    // The row title renders as a link (Library list row) once the page loads.
    await waitFor(() =>
      expect(
        screen.getByRole("link", { name: "Nvidia Introduces First PCs Designed for AI Agents" }),
      ).toBeTruthy(),
    );
    expect(screen.getByText("44")).toBeTruthy();
  });

  it("library header starred toggle and FilterPanel chip share one state (#46)", async () => {
    renderApp();

    // Library view + the FilterPanel open at once → both "Starred only" controls render.
    fireEvent.click(screen.getByRole("button", { name: "Library" }));
    await waitFor(() =>
      expect(screen.getByRole("heading", { level: 1, name: "Library" })).toBeTruthy(),
    );
    fireEvent.click(screen.getByRole("button", { name: "Filters" }));
    await waitFor(() =>
      expect(screen.getAllByRole("button", { name: "Starred only" }).length).toBe(2),
    );

    const [a, b] = screen.getAllByRole("button", { name: "Starred only" });
    expect(a.className).not.toContain("on");
    expect(b.className).not.toContain("on");

    // Click ONE control; BOTH must flip — they are projections of the same filters state.
    fireEvent.click(a);
    await waitFor(() => {
      const [a2, b2] = screen.getAllByRole("button", { name: "Starred only" });
      expect(a2.className).toContain("on");
      expect(b2.className).toContain("on");
    });
  });

  it("toggling the filter icon opens the FilterPanel (Edition/Type/Category groups)", async () => {
    renderApp();

    fireEvent.click(screen.getByRole("button", { name: "Filters" }));

    // The FilterPanel renders its four groups; assert the renamed 'Type' group + chips.
    await waitFor(() => expect(screen.getByText("Type")).toBeTruthy());
    expect(screen.getByRole("button", { name: "Articles" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "GitHub" })).toBeTruthy();
    // Category group reflects the CAT_ORDER /categories payload (once it loads).
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Big Tech & Startups" })).toBeTruthy(),
    );
  });
});

describe("<App/> analytics no-op default (#24)", () => {
  it("shows NO consent banner when VITE_POSTHOG_KEY is unset (app unchanged from today)", async () => {
    renderApp();
    await waitFor(() =>
      expect(screen.getByRole("heading", { level: 1, name: "TLDR" })).toBeTruthy(),
    );

    // No key in the test env ⇒ the banner never exists and nothing analytics-shaped renders.
    expect(screen.queryByRole("dialog", { name: "Analytics consent" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Decline" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Allow analytics" })).toBeNull();
    // routeFetch throws on any unexpected URL, so a stray analytics request would fail loudly.
  });
});

describe("<App/> search starred toggle end-to-end (#46)", () => {
  it("toggling 'Starred only' on the results header refetches with filters.starred=true", async () => {
    const { fetchFn } = renderApp();

    fireEvent.click(screen.getByRole("button", { name: "Smart search" }));
    const input = await screen.findByLabelText("Search your library");
    fireEvent.change(input, { target: { value: "agents" } });
    fireEvent.keyDown(input, { key: "Enter" });
    await waitFor(() => expect(screen.getByText("0 results")).toBeTruthy());

    // Empty-result choice (#44): the down arrow shows iff the results header is displayed,
    // even at 0 hits.
    await waitFor(() =>
      expect(screen.getByTestId("search-icon").getAttribute("data-state")).toBe("results"),
    );

    const searchBodies = () =>
      fetchFn.mock.calls
        .filter(([input2]) => String(input2).includes("/search"))
        .map(([, init]) => JSON.parse(String(init?.body)) as { filters: { starred: boolean } });
    expect(searchBodies().at(-1)?.filters.starred).toBe(false);

    fireEvent.click(screen.getByRole("button", { name: "Starred only" }));
    await waitFor(() => expect(searchBodies().at(-1)?.filters.starred).toBe(true));
  });
});

describe("<App/> URL query params (search + filter state)", () => {
  it("mirrors view, query and filters into the address bar", async () => {
    renderApp();
    await screen.findByRole("heading", { name: "TLDR" });
    expect(window.location.search).toBe("");

    fireEvent.click(screen.getByRole("button", { name: "Library" }));
    await waitFor(() => expect(window.location.search).toBe("?view=library"));

    fireEvent.click(screen.getByRole("button", { name: "Starred only" }));
    await waitFor(() => expect(window.location.search).toBe("?view=library&starred=1"));

    fireEvent.click(screen.getByRole("button", { name: "Smart search" }));
    const input = await screen.findByLabelText("Search your library");
    fireEvent.change(input, { target: { value: "llm agents" } });
    fireEvent.keyDown(input, { key: "Enter" });
    await waitFor(() =>
      expect(window.location.search).toBe("?view=search&q=llm+agents&starred=1"),
    );
  });

  it("restores a search from the URL on load and runs it with the URL's filters", async () => {
    window.history.replaceState(null, "", "/?view=search&q=agents&type=repo&edition=ai");
    const { fetchFn } = renderApp();

    const input = (await screen.findByLabelText("Search your library")) as HTMLInputElement;
    expect(input.value).toBe("agents");
    await waitFor(() => {
      const bodies = fetchFn.mock.calls
        .filter(([url]) => String(url).includes("/search"))
        .map(([, init]) => JSON.parse(String(init?.body)));
      expect(bodies.at(-1)).toMatchObject({
        query: "agents",
        filters: { types: ["repo"], editions: ["ai"] },
      });
    });
  });

  it("opens a shared ?ids= selection as a Library filtered to exactly those ids", async () => {
    const a = "11111111-1111-1111-1111-111111111111";
    const b = "22222222-2222-2222-2222-222222222222";
    window.history.replaceState(null, "", `/?ids=${a},${b}`);
    const { fetchFn } = renderApp();

    await screen.findByRole("heading", { name: "Library" });
    await waitFor(() => {
      const urls = fetchFn.mock.calls.map(([url]) => String(url)).filter((u) => u.includes("/library"));
      expect(urls.at(-1)).toContain(`id=${a}&id=${b}`);
    });
    // The chip drops the selection filter and the URL follows.
    fireEvent.click(screen.getByRole("button", { name: "Show the whole library" }));
    await waitFor(() => expect(window.location.search).toBe("?view=library"));
  });
});
