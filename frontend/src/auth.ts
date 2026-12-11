// The signed-in reader's session token.
//
// Kept in localStorage so a sign-in survives reloads; storage can be missing or throw
// (private windows, file-served shells), so every access is guarded and an in-memory copy
// keeps the session working regardless. The API client attaches the token to every request
// and reports 401s here; <AuthProvider> (account.tsx) listens and drops back to the guest.

const TOKEN_KEY = "recall.sessionToken";

let memoryToken: string | null = null;

export function getToken(): string | null {
  if (memoryToken) return memoryToken;
  try {
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token: string | null): void {
  memoryToken = token;
  try {
    if (token === null) window.localStorage.removeItem(TOKEN_KEY);
    else window.localStorage.setItem(TOKEN_KEY, token);
  } catch {
    // storage unavailable — the in-memory copy still carries this session
  }
}

/** Headers to spread into every API request. */
export function authHeaders(): Record<string, string> {
  const token = getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

const listeners = new Set<() => void>();

/** Called by the API client on a 401: the stored session is expired or revoked. */
export function reportUnauthorized(): void {
  for (const fn of listeners) fn();
}

export function onUnauthorized(fn: () => void): () => void {
  listeners.add(fn);
  return () => {
    listeners.delete(fn);
  };
}
