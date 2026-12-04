// @vitest-environment jsdom
//
// Agent selection: checkboxes only exist inside the provider; the bar copies the agent paste.

import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SelectBox, SelectionBar, SelectionProvider } from "./selection";

const A = { id: "11111111-1111-1111-1111-111111111111", title: "First", url: "https://a.test/1" };
const B = { id: "22222222-2222-2222-2222-222222222222", title: "Second", url: "https://b.test/2" };

afterEach(() => {
  cleanup();
  Reflect.deleteProperty(navigator, "clipboard");
});

function Harness({ onOpen = () => {} }: { onOpen?: (ids: string[]) => void }) {
  return (
    <SelectionProvider>
      <SelectBox it={A} />
      <SelectBox it={B} />
      <SelectionBar onOpenSelection={onOpen} />
    </SelectionProvider>
  );
}

describe("selection", () => {
  it("renders no checkbox outside a provider", () => {
    render(<SelectBox it={A} />);
    expect(screen.queryByRole("checkbox")).toBeNull();
  });

  it("shows the bar only while something is ticked, counts, and clears", () => {
    render(<Harness />);
    expect(screen.queryByRole("region", { name: "Selected articles" })).toBeNull();

    const [first, second] = screen.getAllByRole("checkbox");
    fireEvent.click(first);
    fireEvent.click(second);
    expect(screen.getByText("2 selected")).toBeTruthy();

    fireEvent.click(first);
    expect(screen.getByText("1 selected")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Clear selection" }));
    expect(screen.queryByRole("region", { name: "Selected articles" })).toBeNull();
    expect((second as HTMLInputElement).checked).toBe(false);
  });

  it("copies the agent paste in tick order and opens the selection", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    const onOpen = vi.fn();
    render(<Harness onOpen={onOpen} />);

    const [first, second] = screen.getAllByRole("checkbox");
    fireEvent.click(second);
    fireEvent.click(first);
    fireEvent.click(screen.getByRole("button", { name: "Copy for agent" }));

    await waitFor(() => expect(writeText).toHaveBeenCalledTimes(1));
    const paste = writeText.mock.calls[0][0] as string;
    expect(paste).toContain(`ids=${B.id},${A.id}`);
    expect(paste).toContain("1. Second — https://b.test/2");
    await screen.findByRole("button", { name: "Copied!" });

    fireEvent.click(screen.getByRole("button", { name: "View selection" }));
    expect(onOpen).toHaveBeenCalledWith([B.id, A.id]);
  });
});
