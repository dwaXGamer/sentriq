"use client";
import { useEffect, useState } from "react";

/** Reads #token=... once, then removes it from the address bar. undefined = not read yet. */
export function useLinkToken() {
  const [token, setToken] = useState<string | null | undefined>(undefined);
  useEffect(() => {
    const t = new URLSearchParams(location.hash.slice(1)).get("token");
    setToken((old) => old ?? t);
    if (t) history.replaceState(null, "", location.pathname);
  }, []);
  return token;
}
