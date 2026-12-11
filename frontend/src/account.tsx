// Reader accounts — email + password. Signing in swaps the guest's shared state for the
// reader's own saved library and read marks (every per-reader query is refetched).
//
// recall.css is BYTE-IDENTICAL — inline styles with the design system's variables.

import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { getMe, postLogin, postLogout, postSignup } from "./api/client";
import { getToken, onUnauthorized, setToken } from "./auth";
import { AuthContext, useAuth } from "./authContext";
import type { AuthApi, Credentials } from "./authContext";
import type { AuthUser } from "./types";

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [inviteRequired, setInviteRequired] = useState(false);

  // Who the reader is changed: everything fetched as the previous identity is stale.
  const become = useCallback(
    (token: string | null, next: AuthUser | null) => {
      setToken(token);
      setUser(next);
      void queryClient.resetQueries();
    },
    [queryClient],
  );

  useEffect(() => {
    let live = true;
    getMe()
      .then((state) => {
        if (!live) return;
        setUser(state.user);
        setInviteRequired(state.invite_required);
      })
      .catch((err: unknown) => {
        // A dead stored session: drop it and carry on as the guest. Anything else
        // (API unreachable) is left to the app's own error states.
        if (live && (err as { status?: number }).status === 401) become(null, null);
      });
    const off = onUnauthorized(() => {
      if (getToken()) become(null, null);
    });
    return () => {
      live = false;
      off();
    };
  }, [become]);

  const api = useMemo<AuthApi>(
    () => ({
      user,
      inviteRequired,
      signIn: async ({ email, password }: Credentials) => {
        const session = await postLogin({ email, password });
        become(session.token, session.user);
      },
      signUp: async ({ email, password, displayName, inviteCode }: Credentials) => {
        const session = await postSignup({
          email,
          password,
          display_name: displayName || undefined,
          invite_code: inviteCode || undefined,
        });
        become(session.token, session.user);
      },
      signOut: async () => {
        try {
          await postLogout();
        } catch {
          // best effort — the local sign-out below happens regardless
        }
        become(null, null);
      },
    }),
    [user, inviteRequired, become],
  );

  return <AuthContext.Provider value={api}>{children}</AuthContext.Provider>;
}

const field = {
  font: "inherit",
  fontSize: 14,
  width: "100%",
  padding: "8px 10px",
  color: "var(--ink)",
  background: "var(--paper)",
  border: "1px solid var(--line)",
  borderRadius: 8,
  outline: "none",
} as const;

const linkBtn = {
  background: "none",
  border: "none",
  padding: 0,
  cursor: "pointer",
  font: "inherit",
  fontSize: 12.5,
  fontWeight: 600,
  color: "var(--accent)",
} as const;

/** The body of the top bar's account panel: who you are, or the sign-in / sign-up form. */
export function AccountPane() {
  const auth = useAuth();
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [inviteCode, setInviteCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (auth.user) {
    return (
      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        <div style={{ fontSize: 13, color: "var(--ink-3)", lineHeight: 1.5 }}>
          Your stars and read marks are saved to this account.
        </div>
        <button
          className="rc-btn ghost"
          onClick={() => void auth.signOut()}
          style={{ padding: "7px 12px", fontSize: 13, alignSelf: "flex-start" }}
        >
          Sign out
        </button>
      </div>
    );
  }

  const signup = mode === "signup";
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      const creds = { email: email.trim(), password, displayName: displayName.trim(), inviteCode };
      await (signup ? auth.signUp(creds) : auth.signIn(creds));
    } catch (err) {
      const status = (err as { status?: number }).status;
      setError(
        status === 0 || !(err instanceof Error)
          ? "Couldn’t reach the server. Try again."
          : err.message,
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <form
      onSubmit={(e) => void submit(e)}
      style={{ display: "flex", flexDirection: "column", gap: 9 }}
    >
      <div style={{ fontSize: 13, color: "var(--ink-3)", lineHeight: 1.5 }}>
        {signup
          ? "Create an account to keep your own saved library."
          : "Sign in to keep your own saved library."}
      </div>
      {signup && (
        <input
          aria-label="Name (optional)"
          placeholder="Name (optional)"
          autoComplete="name"
          value={displayName}
          onChange={(e) => setDisplayName(e.target.value)}
          style={field}
        />
      )}
      <input
        aria-label="Email"
        type="email"
        placeholder="Email"
        autoComplete="email"
        required
        value={email}
        onChange={(e) => setEmail(e.target.value)}
        style={field}
      />
      <input
        aria-label="Password"
        type="password"
        placeholder={signup ? "Password (8+ characters)" : "Password"}
        autoComplete={signup ? "new-password" : "current-password"}
        required
        minLength={signup ? 8 : undefined}
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        style={field}
      />
      {signup && auth.inviteRequired && (
        <input
          aria-label="Invite code"
          placeholder="Invite code"
          autoComplete="off"
          required
          value={inviteCode}
          onChange={(e) => setInviteCode(e.target.value)}
          style={field}
        />
      )}
      {error && (
        <div role="alert" style={{ fontSize: 12.5, color: "var(--ink-2)", lineHeight: 1.4 }}>
          {error}
        </div>
      )}
      <button
        type="submit"
        className="rc-btn primary"
        disabled={busy}
        style={{ padding: "8px 12px", fontSize: 13.5 }}
      >
        {busy ? "One moment…" : signup ? "Create account" : "Sign in"}
      </button>
      <button
        type="button"
        style={{ ...linkBtn, alignSelf: "flex-start" }}
        onClick={() => {
          setMode(signup ? "signin" : "signup");
          setError(null);
        }}
      >
        {signup ? "Have an account? Sign in" : "New here? Create an account"}
      </button>
    </form>
  );
}
