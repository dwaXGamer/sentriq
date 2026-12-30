"use client";
import { useCallback, useEffect, useState } from "react";

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

export const orgId = {
  get: () => (typeof window === "undefined" ? null : localStorage.getItem("sentriq-org")),
  set: (id: string | null) => (id ? localStorage.setItem("sentriq-org", id) : localStorage.removeItem("sentriq-org")),
};

export async function api<T = any>(path: string, method = "GET", body?: unknown): Promise<T> {
  const org = orgId.get();
  let r: Response;
  try {
    r = await fetch(`/api/v1${path}`, {
      method, credentials: "same-origin",
      headers: { ...(body !== undefined && { "Content-Type": "application/json" }), ...(org && { "X-Organisation-Id": org }) },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "We could not reach Sentriq. Check your connection and try again.");
  }
  if (r.headers.get("content-type")?.includes("application/pdf")) return (await r.blob()) as T;
  const data = await r.json().catch(() => null);
  if (!r.ok) {
    const d = data?.detail;
    const text = typeof d === "string" ? d : Array.isArray(d) ? d.map((x) => String(x.msg).replace(/^Value error, /, "")).join(". ") : "Something went wrong. Please try again.";
    throw new ApiError(r.status, text);
  }
  return data;
}

export function useApi<T = any>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const reload = useCallback(async () => {
    if (!path) return;
    try { setData(await api<T>(path)); setError(null); } catch (e) { setError(e as ApiError); }
  }, [path]);
  useEffect(() => { reload(); }, [reload]);
  return { data, error, reload, setData };
}

export const AREAS: Record<string, string> = { email: "Email", website: "Website", dns: "DNS and domain", exposure: "Exposure", privacy: "Data protection" };
export const STATUS: Record<string, string> = {
  OPEN: "Open", ACKNOWLEDGED: "Seen", IN_PROGRESS: "In progress", RESOLVED: "Fixed", ACCEPTED_RISK: "Risk accepted", REOPENED: "Came back",
  PENDING: "Waiting for DNS record", VERIFIED: "Verified", FAILED: "Not verified yet", EXPIRED: "Code expired", REVOKED: "Verification lost",
};
export const RUN: Record<string, string> = { QUEUED: "Waiting to start", RUNNING: "Running", COMPLETED: "Complete", PARTIAL: "Partly complete", FAILED: "Did not finish" };
export const when = (s?: string | null) => (s ? new Date(s).toLocaleDateString("en-ZW", { day: "numeric", month: "short", year: "numeric" }) : "-");
export const whenTime = (s: string) => new Date(s).toLocaleString("en-ZW", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
export const initials = (name: string) => name.trim().split(/\s+/).slice(0, 2).map((x) => x[0]).join("").toUpperCase();
