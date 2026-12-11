// Account context + hook, split from account.tsx so that file exports only components
// (react-refresh). Outside an <AuthProvider> everyone is the guest and sign-in is inert.

import { createContext, useContext } from "react";
import type { AuthUser } from "./types";

export interface Credentials {
  email: string;
  password: string;
  displayName?: string;
  inviteCode?: string;
}

export interface AuthApi {
  /** null = browsing as the guest (the shared, account-less library state). */
  user: AuthUser | null;
  /** Creating an account on this deployment needs an invite code. */
  inviteRequired: boolean;
  signIn: (c: Credentials) => Promise<void>;
  signUp: (c: Credentials) => Promise<void>;
  signOut: () => Promise<void>;
}

const inert = async () => {};

export const AuthContext = createContext<AuthApi>({
  user: null,
  inviteRequired: false,
  signIn: inert,
  signUp: inert,
  signOut: inert,
});

export function useAuth(): AuthApi {
  return useContext(AuthContext);
}
