"use client";
import { createContext, useContext } from "react";
export type Org = { id: string; name: string; role: "OWNER" | "ADMIN" | "ANALYST" | "VIEWER"; plan: string; limits: Record<string, number>; [k: string]: any };
export type Me = { id: string; name: string; email: string; mfa_enabled: boolean; is_platform_admin: boolean; has_password: boolean; google: boolean; created_at: string };
export const OrgContext = createContext<{ org: Org; me: Me; refresh: () => Promise<void> } | null>(null);
export const useOrg = () => useContext(OrgContext)!;
export const can = (o: Org, what: "assess" | "own" | "fix") => (what === "own" ? o.role === "OWNER" : what === "assess" ? ["OWNER", "ADMIN"].includes(o.role) : o.role !== "VIEWER");
