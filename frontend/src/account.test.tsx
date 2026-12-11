// @vitest-environment jsdom
//
// Reader accounts: the account pane signs a reader up / in / out, the session token rides
// on every API call afterwards, and a dead session quietly falls back to the guest.

import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AccountPane, AuthProvider } from "./account";
import { getEditions } from "./api/client";
import { getToken, setToken } from "./auth";
import { useAuth } from "./authContext";

const ADA = { id: "11111111-1111-4111-8111-111111111111", email: "ada@example.com", display_name: null };

/** A tiny accounts backend: one known reader, one live token. */
function mockBackend({ inviteRequired = false } = {}) {
  const live = new Set<string>();
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const bearer = new Headers(init?.headers).get("Authorization")?.replace("Bearer ", "") ?? null;
    const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, string>) : {};
    const json = (payload: unknown, status = 200) =>
      new Response(JSON.stringify(payload), { status, headers: { "Content-Type": "application/json" } });
    if (bearer && !live.has(bearer)) return json({ detail: "session expired — sign in again" }, 401);
    if (url.endsWith("/auth/me")) return json({ user: bearer ? ADA : null, invite_required: inviteRequired });
    if (url.endsWith("/auth/login") || url.endsWith("/auth/signup")) {
      if (url.endsWith("/auth/login") && body.password !== "correct horse")
        return json({ detail: "Wrong email or password." }, 401);
      live.add("tok-1");
      return json({ token: "tok-1", user: ADA });
    }
    if (url.endsWith("/auth/logout")) {
      if (bearer) live.delete(bearer);
      return json({ ok: true });
    }
    return json([]);
  });
  vi.stubGlobal("fetch", fetchMock);
  return { fetchMock, live };
}

function Who() {
  const { user } = useAuth();
  return <div data-testid="who">{user ? user.email : "guest"}</div>;
}

function renderPane() {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <AuthProvider>
        <Who />
        <AccountPane />
      </AuthProvider>
    </QueryClientProvider>,
  );
}

const who = () => screen.getByTestId("who").textContent;

afterEach(() => {
  cleanup();
  setToken(null);
  vi.unstubAllGlobals();
});

describe("reader accounts", () => {
  it("signs in, sends the token on API calls, and signs out", async () => {
    const { fetchMock } = mockBackend();
    renderPane();
    expect(who()).toBe("guest");

    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "ada@example.com" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "nope nope" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect((await screen.findByRole("alert")).textContent).toBe("Wrong email or password.");
    expect(getToken()).toBeNull();

    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "correct horse" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(who()).toBe("ada@example.com"));
    expect(getToken()).toBe("tok-1");

    await getEditions();
    const call = fetchMock.mock.calls.find(([u]) => String(u).endsWith("/editions"));
    expect(new Headers(call?.[1]?.headers).get("Authorization")).toBe("Bearer tok-1");

    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    await waitFor(() => expect(who()).toBe("guest"));
    expect(getToken()).toBeNull();
  });

  it("creates an account, asking for an invite code only when the server requires one", async () => {
    const { fetchMock } = mockBackend({ inviteRequired: true });
    renderPane();
    fireEvent.click(screen.getByRole("button", { name: /create an account/i }));
    const invite = await screen.findByLabelText("Invite code");
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "ada@example.com" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "correct horse" } });
    fireEvent.change(invite, { target: { value: "let-me-in" } });
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));
    await waitFor(() => expect(who()).toBe("ada@example.com"));
    const call = fetchMock.mock.calls.find(([u]) => String(u).endsWith("/auth/signup"));
    expect(JSON.parse(String(call?.[1]?.body))).toMatchObject({
      email: "ada@example.com",
      invite_code: "let-me-in",
    });
  });

  it("restores a saved session on load and drops a dead one", async () => {
    const { live } = mockBackend();
    live.add("tok-1");
    setToken("tok-1");
    renderPane();
    await waitFor(() => expect(who()).toBe("ada@example.com"));

    // The session is revoked server-side: the next API call 401s and the reader is a guest again.
    live.clear();
    await expect(getEditions()).rejects.toThrow(/401/);
    await waitFor(() => expect(who()).toBe("guest"));
    expect(getToken()).toBeNull();
  });
});
