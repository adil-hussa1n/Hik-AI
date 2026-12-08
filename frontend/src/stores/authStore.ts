import { create } from "zustand";
import type { User } from "../types/api";

interface AuthState {
  token: string | null;
  user: User | null;
  setAuth: (token: string, user: User) => void;
  logout: () => void;
}

const TOKEN_KEY = "hik_ai_token";
const USER_KEY = "hik_ai_user";

function safeGetItem(key: string): string | null {
  try {
    if (typeof window !== "undefined" && window.localStorage && typeof window.localStorage.getItem === "function") {
      return window.localStorage.getItem(key);
    }
  } catch {
    // ignore storage errors
  }
  return null;
}

function safeSetItem(key: string, val: string): void {
  try {
    if (typeof window !== "undefined" && window.localStorage && typeof window.localStorage.setItem === "function") {
      window.localStorage.setItem(key, val);
    }
  } catch {
    // ignore storage errors
  }
}

function safeRemoveItem(key: string): void {
  try {
    if (typeof window !== "undefined" && window.localStorage && typeof window.localStorage.removeItem === "function") {
      window.localStorage.removeItem(key);
    }
  } catch {
    // ignore storage errors
  }
}

function readInitialUser(): User | null {
  try {
    const raw = safeGetItem(USER_KEY);
    return raw ? (JSON.parse(raw) as User) : null;
  } catch {
    return null;
  }
}

export const useAuthStore = create<AuthState>((set) => ({
  token: safeGetItem(TOKEN_KEY),
  user: readInitialUser(),
  setAuth: (token, user) => {
    safeSetItem(TOKEN_KEY, token);
    safeSetItem(USER_KEY, JSON.stringify(user));
    set({ token, user });
  },
  logout: () => {
    safeRemoveItem(TOKEN_KEY);
    safeRemoveItem(USER_KEY);
    set({ token: null, user: null });
  },
}));
