// Clipboard helper shared by the share popover and the agent-selection bar.

/**
 * Copy `text` to the clipboard: navigator.clipboard first, hidden-textarea
 * execCommand("copy") when the async API is unavailable or rejects. Best-effort
 * — never throws into the popover.
 */
export async function copyText(text: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(text);
    return;
  } catch {
    // clipboard API unavailable (older WebViews) or permission-rejected — fall through.
  }
  try {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    document.body.removeChild(ta);
  } catch {
    // nothing left to try — the "Copied!" hint stays best-effort.
  }
}
