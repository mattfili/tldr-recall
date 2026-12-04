// Article selection — tick rows in Library / Search, then hand the set to an agent.
//
// A small context (selectionContext.ts) so rows don't need the selection prop-drilled through
// every view. Selection is session state: it survives view switches, filter changes and
// pagination, and is cleared explicitly.
//
// recall.css is BYTE-IDENTICAL — the checkbox and bar are inline-styled with the design
// system's CSS variables.

import { useCallback, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { copyText } from "./clipboard";
import { SelectionContext, useSelection } from "./selectionContext";
import type { Picked, SelectionApi } from "./selectionContext";
import { buildAgentPaste, MAX_IDS, selectionUrl } from "./urlState";

export function SelectionProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Picked[]>([]);
  const toggle = useCallback((it: Picked) => {
    setItems((cur) => {
      if (cur.some((c) => c.id === it.id))
        return cur.filter((c) => c.id !== it.id);
      if (cur.length >= MAX_IDS) return cur; // the URL grammar caps a selection at MAX_IDS
      return [...cur, { id: it.id, title: it.title, url: it.url }];
    });
  }, []);
  const clear = useCallback(() => setItems([]), []);
  const api = useMemo<SelectionApi>(() => {
    const ids = new Set(items.map((it) => it.id));
    return { enabled: true, items, has: (id) => ids.has(id), toggle, clear };
  }, [items, toggle, clear]);
  return (
    <SelectionContext.Provider value={api}>
      {children}
    </SelectionContext.Provider>
  );
}

/** The per-row checkbox. Renders nothing outside a SelectionProvider. */
export function SelectBox({ it, size = 15 }: { it: Picked; size?: number }) {
  const sel = useSelection();
  if (!sel.enabled) return null;
  return (
    <input
      type="checkbox"
      checked={sel.has(it.id)}
      onChange={() => sel.toggle(it)}
      aria-label={`Select “${it.title}” for an agent`}
      title="Select for an agent"
      style={{
        width: size,
        height: size,
        margin: 0,
        flex: "none",
        cursor: "pointer",
        accentColor: "var(--accent)",
      }}
    />
  );
}

/**
 * Floating action bar, shown while anything is selected: copy the agent paste, open the
 * selection as its own Library view, or clear.
 */
export function SelectionBar({
  onOpenSelection,
  mob = false,
}: {
  onOpenSelection: (ids: string[]) => void;
  mob?: boolean;
}) {
  const sel = useSelection();
  const [copied, setCopied] = useState(false);
  if (!sel.enabled || sel.items.length === 0) return null;
  const n = sel.items.length;

  const copy = async () => {
    await copyText(buildAgentPaste(sel.items));
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1600);
  };

  const ghost = {
    background: "none",
    border: "none",
    cursor: "pointer",
    font: "inherit",
    fontSize: 13,
    fontWeight: 600,
    color: "var(--ink-3)",
    padding: "6px 8px",
  } as const;

  return (
    <div
      role="region"
      aria-label="Selected articles"
      style={{
        position: "fixed",
        left: "50%",
        // Bottom-docked, lifted above the analytics consent banner while that is showing
        // (ConsentBanner publishes its height as --rc-bottom-inset).
        bottom: `calc(var(--rc-bottom-inset, 0px) + ${mob ? 14 : 24}px)`,
        transform: "translateX(-50%)",
        zIndex: 40,
        display: "flex",
        alignItems: "center",
        gap: mob ? 4 : 10,
        maxWidth: "calc(100vw - 20px)",
        padding: mob ? "8px 10px" : "9px 12px 9px 18px",
        background: "var(--surface)",
        border: "1px solid var(--line)",
        borderRadius: 14,
        boxShadow: "var(--shadow-md)",
        whiteSpace: "nowrap",
      }}
    >
      <span
        className="mono"
        style={{ fontSize: 12, color: "var(--ink-2)", fontWeight: 600 }}
      >
        {n} selected
      </span>
      <button
        className="rc-btn primary"
        onClick={() => void copy()}
        title={selectionUrl(sel.items.map((it) => it.id))}
        style={{ padding: "7px 13px", borderRadius: 9, fontSize: 13 }}
      >
        {copied ? "Copied!" : "Copy for agent"}
      </button>
      {!mob && (
        <button
          style={ghost}
          onClick={() => onOpenSelection(sel.items.map((it) => it.id))}
        >
          View selection
        </button>
      )}
      <button style={ghost} onClick={sel.clear} aria-label="Clear selection">
        Clear
      </button>
    </div>
  );
}
