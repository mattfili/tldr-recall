// Article-selection context + hook (components live in selection.tsx).
//
// Without a provider the hook reports `enabled: false`, so rows render NO checkbox — component
// tests and the Editorial view are untouched.

import { createContext, useContext } from "react";
import type { Content } from "./types";

export type Picked = Pick<Content, "id" | "title" | "url">;

export interface SelectionApi {
  enabled: boolean;
  /** Selected items in the order they were ticked. */
  items: Picked[];
  has: (id: string) => boolean;
  toggle: (it: Picked) => void;
  clear: () => void;
}

const DISABLED: SelectionApi = {
  enabled: false,
  items: [],
  has: () => false,
  toggle: () => {},
  clear: () => {},
};

export const SelectionContext = createContext<SelectionApi>(DISABLED);

export function useSelection(): SelectionApi {
  return useContext(SelectionContext);
}
