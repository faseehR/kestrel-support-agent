"use client";

import { useCallback, useMemo, useSyncExternalStore } from "react";
import { session, type User } from "./api";

// Reads the signed-in user from localStorage without hydration mismatches.
const listeners = new Set<() => void>();
function subscribe(callback: () => void) {
  listeners.add(callback);
  window.addEventListener("storage", callback);
  return () => {
    listeners.delete(callback);
    window.removeEventListener("storage", callback);
  };
}
const snapshot = () => {
  try { return localStorage.getItem("kestrel.user"); } catch { return null; }
};

export function notifySession() {
  listeners.forEach((l) => l());
}

export function useSession() {
  const raw = useSyncExternalStore(subscribe, snapshot, () => null);
  const user = useMemo<User | null>(() => {
    if (!raw) return null;
    try { return JSON.parse(raw) as User; } catch { return null; }
  }, [raw]);
  const signOut = useCallback(() => {
    session.clear();
    notifySession();
  }, []);
  return { user, signOut };
}
