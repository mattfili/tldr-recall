// @vitest-environment jsdom
//
// Analytics wiring for the App/Editorial navigation & engagement events (#analytics-beef):
// view_changed (no-route SPA navigation signal), edition_selected (rail), issue_read
// (mark-on-view, ADR-0002), and filter_applied (Library/Search facet toggle). Mocks the
// analytics seam (never posthog-js) and asserts each event fires with its exact payload —
// deleting any one capture call fails its test (mutation-killing). A SEPARATE file from
// App.test.tsx because that suite needs the REAL analytics module for its no-op-default test.

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import App from "./App";
import type {
  CategoryRef,
  Content,
  Edition,
  IssueDetail,
  IssueSummary,
  Page,
  SearchResponse,
} from "./types";

const mocks = vi.hoisted(() => ({ capture: vi.fn() }));
vi.mock("./analytics", () => ({
  analytics: { capture: mocks.capture },
  hasAnalyticsKey: () => false, // no consent banner — it would only get in the way here
  enableAnalytics: () => {},
}));

const ISSUE_ID = "5e5e6fe1-051c-475e-91c6-f0e941eb1509";

const EDITIONS: Edition[] = [
  { key: "ai", name: "TLDR AI", unread_count: 1, latest_unread: true },
  { key: "founders", name: "TLDR Founders", unread_count: 1, latest_unread: true },
  { key: "tldr", name: "TLDR", unread_count: 1, latest_unread: true },
];

const CATEGORIES: CategoryRef[] = [
  { slug: "headlines", label: "Headlines & Trends", hue: "var(--c-strategy)" },
  { slug: "bigtech", label: "Big Tech & Startups", hue: "var(--c-bigtech)" },
];

const ISSUES: Page<IssueSummary> = {
  items: [
    {
      id: ISSUE_ID,
      edition: { key: "tldr", name: "TLDR" },
      issue_number: "#3120",
      published_at: "2026-06-02",
      subject: "TLDR",
      subtitle: "Nvidia's AI PCs and more.",
      content_count: 20,
      read_state: "unread",
    },
  ],
  total: 1,
  limit: 50,
  offset: 0,
};

const CONTENT: Content = {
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
  issue: { id: ISSUE_ID, issue_number: "#3120", published_at: "2026-06-02" },
  appearances: [],
  starred: false,
};

const DETAIL: IssueDetail = {
  issue: {
    id: ISSUE_ID,
    edition: { key: "tldr", name: "TLDR" },
    issue_number: "#3120",
    published_at: "2026-06-02",
    subject: "TLDR",
    subtitle: "Nvidia's AI PCs and more.",
  },
  sections: [
    {
      category: { slug: "bigtech", label: "Big Tech & Startups", hue: "var(--c-bigtech)" },
      content: [CONTENT],
    },
  ],
};

const LIBRARY_PAGE: Page<Content> = {
  items: [{ ...CONTENT, appearances: [] }],
  total: 44,
  limit: 16,
  offset: 0,
};

const EMPTY_SEARCH: SearchResponse = {
  items: [],
  total: 0,
  limit: 12,
  offset: 0,
  detected: { types: [], negations: [] },
};

function routeFetch(url: string, method: string): unknown {
  if (url.includes("/read") && method === "PUT") return { issue_id: ISSUE_ID, read_state: "read" };
  if (url.endsWith("/editions")) return EDITIONS;
  if (url.endsWith("/categories")) return CATEGORIES;
  if (url.includes("/search")) return EMPTY_SEARCH;
  if (url.includes("/collections")) return [];
  if (url.includes("/library")) return LIBRARY_PAGE;
  if (url.includes("/issues?")) return ISSUES;
  if (url.includes(`/issues/${ISSUE_ID}`)) return DETAIL;
  throw new Error(`unexpected fetch: ${url}`);
}

class NoopIntersectionObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
  takeRecords() {
    return [];
  }
}

beforeEach(() => {
  vi.stubGlobal("IntersectionObserver", NoopIntersectionObserver);
  vi.stubGlobal("scrollTo", vi.fn()); // jsdom has no window.scrollTo (go()/setEdition call it)
  vi.stubGlobal(
    "fetch",
    vi.fn((input: unknown, init?: { method?: string }) =>
      Promise.resolve(
        new Response(JSON.stringify(routeFetch(String(input), init?.method ?? "GET")), {
          status: 200,
        }),
      ),
    ),
  );
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
  mocks.capture.mockReset();
  // The app mirrors view/query/filters into the address bar — reset it between tests.
  window.history.replaceState(null, "", "/");
});

function renderApp() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <App />
    </QueryClientProvider>,
  );
}

const fired = (event: string) => mocks.capture.mock.calls.filter(([e]) => e === event);

describe("<App/> navigation & engagement analytics (#analytics-beef)", () => {
  it("fires issue_read on editorial mark-on-view (ADR-0002), with issue_id + edition", async () => {
    renderApp();
    await waitFor(() =>
      expect(mocks.capture).toHaveBeenCalledWith("issue_read", {
        issue_id: ISSUE_ID,
        edition: "tldr",
      }),
    );
  });

  it("fires edition_selected when an edition is chosen in the rail", async () => {
    renderApp();
    await waitFor(() => expect(screen.getByText("TLDR AI")).toBeTruthy());

    fireEvent.click(screen.getByRole("button", { name: /TLDR AI/ }));
    expect(mocks.capture).toHaveBeenCalledWith("edition_selected", {
      edition_key: "ai",
      source: "editorial_rail",
    });
  });

  it("fires view_changed { from, to } on Editorial→Library navigation", async () => {
    renderApp();
    await waitFor(() =>
      expect(screen.getByRole("heading", { level: 1, name: "TLDR" })).toBeTruthy(),
    );

    fireEvent.click(screen.getByRole("button", { name: "Library" }));
    expect(mocks.capture).toHaveBeenCalledWith("view_changed", {
      from: "editorial",
      to: "library",
    });
  });

  it("fires filter_applied with dim/value/state/active_count when a facet is toggled", async () => {
    renderApp();
    await waitFor(() =>
      expect(screen.getByRole("heading", { level: 1, name: "TLDR" })).toBeTruthy(),
    );

    // Filter icon switches to Library and opens the FilterPanel.
    fireEvent.click(screen.getByRole("button", { name: "Filters" }));
    const chip = await screen.findByRole("button", { name: "Big Tech & Startups" });
    fireEvent.click(chip);

    expect(mocks.capture).toHaveBeenCalledWith("filter_applied", {
      dim: "categories",
      value: "bigtech",
      state: "on",
      active_count: 1,
    });
    // Sanity: switching into Library via the filter icon also emitted the nav event once.
    expect(fired("view_changed")).toHaveLength(1);
  });
});
