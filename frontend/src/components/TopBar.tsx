// Top bar — present on every view. Ported from tldr-web/prototype.jsx TopBar.
// #3 scope: Editorial is the real view; Library/Search route to placeholders.
// The account 'user' icon opens the account panel: who is signed in, or sign in / sign up.

import { useEffect, useRef, useState } from "react";
import { AccountPane } from "../account";
import { useAuth } from "../authContext";
import type { CategoryRef, Edition, LibraryFilters } from "../types";
import { Ico, Logo } from "./atoms";
import type { IcoName } from "./atoms";
import { FilterPanel } from "./FilterPanel";

export type View = "editorial" | "library" | "search";

/** Everything the Library FilterPanel needs, threaded through the TopBar from App. */
export interface FilterPanelProps {
  editions: Edition[];
  categories: CategoryRef[];
  filters: LibraryFilters;
  onToggleVal: (dim: "types" | "editions" | "categories", val: string) => void;
  onToggleStarred: () => void;
  onClear: () => void;
}

function IconBtn({
  name,
  on = false,
  onClick,
  title,
  badge = false,
}: {
  name: IcoName;
  on?: boolean;
  onClick?: () => void;
  title: string;
  badge?: boolean;
}) {
  return (
    <button
      onClick={onClick}
      title={title}
      aria-label={title}
      style={{
        position: "relative",
        width: 38,
        height: 38,
        borderRadius: 9,
        border: "1px solid " + (on ? "var(--ink)" : "transparent"),
        background: on ? "var(--ink)" : "transparent",
        color: on ? "var(--paper)" : "var(--ink-2)",
        cursor: "pointer",
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        transition: "background .12s, color .12s, border-color .12s",
      }}
      onMouseEnter={(e) => {
        if (!on) e.currentTarget.style.background = "var(--surface-2)";
      }}
      onMouseLeave={(e) => {
        if (!on) e.currentTarget.style.background = "transparent";
      }}
    >
      <Ico name={name} s={19} />
      {/* active-filters badge dot — inline style + var(--accent) (recall.css is never edited) */}
      {badge && (
        <span
          aria-hidden
          style={{
            position: "absolute",
            top: 6,
            right: 6,
            width: 7,
            height: 7,
            borderRadius: 999,
            background: "var(--accent)",
          }}
        />
      )}
    </button>
  );
}

// Account panel: the signed-in reader (or "Guest") above the sign-in / sign-out pane.
function AccountPanel({ onClose, mob }: { onClose: () => void; mob: boolean }) {
  const { user } = useAuth();
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const off = (e: PointerEvent) => {
      const t = e.target as HTMLElement | null;
      if (!ref.current?.contains(t) && !t?.closest("[data-account-btn]")) onClose();
    };
    document.addEventListener("pointerdown", off, true);
    return () => document.removeEventListener("pointerdown", off, true);
  }, [onClose]);

  return (
    <div
      ref={ref}
      style={{
        position: "absolute",
        top: "100%",
        right: mob ? 14 : 28,
        marginTop: 6,
        zIndex: 30,
        background: "var(--surface)",
        border: "1px solid var(--line)",
        borderRadius: "var(--r-md)",
        boxShadow: "var(--shadow-lg)",
        padding: 16,
        width: 280,
        maxWidth: "calc(100vw - 28px)",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 11, marginBottom: 12 }}>
        <span
          style={{
            width: 38,
            height: 38,
            borderRadius: 999,
            background: "var(--surface-2)",
            border: "1px solid var(--line)",
            display: "inline-flex",
            alignItems: "center",
            justifyContent: "center",
            color: "var(--ink-3)",
            flex: "none",
          }}
        >
          <Ico name="user" s={20} />
        </span>
        <div style={{ minWidth: 0 }}>
          <div style={{ fontSize: 14.5, fontWeight: 600, color: "var(--ink)" }}>
            {user ? user.display_name || user.email.split("@")[0] : "Guest"}
          </div>
          <div
            className="mono"
            style={{
              fontSize: 11.5,
              color: "var(--ink-4)",
              whiteSpace: "nowrap",
              overflow: "hidden",
              textOverflow: "ellipsis",
            }}
          >
            {user ? user.email : "not signed in"}
          </div>
        </div>
      </div>
      <div style={{ borderTop: "1px solid var(--line-2)", paddingTop: 12 }}>
        <AccountPane />
      </div>
    </div>
  );
}

export function TopBar({
  view,
  onGo,
  dark,
  onToggleDark,
  filterOpen,
  onToggleFilter,
  filterCount,
  filterPanelProps,
  mob = false,
}: {
  view: View;
  onGo: (v: View) => void;
  dark: boolean;
  onToggleDark: () => void;
  filterOpen: boolean;
  onToggleFilter: () => void;
  filterCount: number;
  filterPanelProps: FilterPanelProps;
  mob?: boolean;
}) {
  const [accountOpen, setAccountOpen] = useState(false);
  const { user } = useAuth();

  const Tab = ({ id, label }: { id: View; label: string }) => (
    <button
      onClick={() => onGo(id)}
      style={{
        background: "none",
        border: "none",
        cursor: "pointer",
        font: "inherit",
        padding: "6px 2px",
        fontSize: 14.5,
        fontWeight: 600,
        letterSpacing: "-0.01em",
        position: "relative",
        color: view === id ? "var(--ink)" : "var(--ink-3)",
        transition: "color .12s",
      }}
    >
      {label}
      <span
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          bottom: -19,
          height: 2,
          borderRadius: 2,
          background: view === id ? "var(--ink)" : "transparent",
        }}
      />
    </button>
  );

  return (
    <header
      style={{
        position: "sticky",
        top: 0,
        zIndex: 20,
        background: "color-mix(in oklch, var(--paper) 86%, transparent)",
        backdropFilter: "saturate(1.4) blur(10px)",
        borderBottom: "1px solid var(--line)",
      }}
    >
      <div
        style={{
          maxWidth: 1180,
          margin: "0 auto",
          height: 60,
          // Tighter gutters on mobile so the nav + icons fit without overflow.
          padding: mob ? "0 14px" : "0 28px",
          display: "flex",
          alignItems: "center",
          gap: mob ? 14 : 26,
        }}
      >
        <button
          onClick={() => onGo("editorial")}
          style={{ background: "none", border: "none", cursor: "pointer", padding: 0 }}
        >
          {/* mobile: drop the TL;DR mark, keep just the "Recall" wordmark */}
          <Logo size={17} mark={!mob} />
        </button>
        <nav style={{ display: "flex", gap: mob ? 14 : 22 }}>
          <Tab id="editorial" label="Editorial" />
          <Tab id="library" label="Library" />
        </nav>
        <div style={{ flex: 1 }} />
        <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
          <IconBtn
            name="search"
            title="Smart search"
            on={view === "search"}
            onClick={() => onGo("search")}
          />
          <IconBtn
            name="filter"
            title="Filters"
            on={filterOpen}
            badge={filterCount > 0}
            onClick={onToggleFilter}
          />
          {/* divider hides on mobile (search/filter/theme stay) */}
          {!mob && (
            <div style={{ width: 1, height: 22, background: "var(--line)", margin: "0 6px" }} />
          )}
          <IconBtn name={dark ? "sun" : "moon"} title="Toggle theme" onClick={onToggleDark} />
          <span data-account-btn style={{ display: "inline-flex" }}>
            <IconBtn
              name="user"
              title={user ? `Account — ${user.email}` : "Sign in"}
              on={accountOpen}
              badge={!!user}
              onClick={() => setAccountOpen((o) => !o)}
            />
          </span>
        </div>
      </div>
      {filterOpen && (
        <FilterPanel
          editions={filterPanelProps.editions}
          categories={filterPanelProps.categories}
          filters={filterPanelProps.filters}
          onToggleVal={filterPanelProps.onToggleVal}
          onToggleStarred={filterPanelProps.onToggleStarred}
          onClear={filterPanelProps.onClear}
          filterCount={filterCount}
          mob={mob}
        />
      )}
      {accountOpen && <AccountPanel onClose={() => setAccountOpen(false)} mob={mob} />}
    </header>
  );
}
