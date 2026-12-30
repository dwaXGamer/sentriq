"use client";
import { useState } from "react";
import { Field, Form, Loading, Notice, Title } from "@/components/ui";
import { api, initials, useApi } from "@/lib/api";
import { can, useOrg } from "@/lib/org";

const ROLES: Record<string, [string, string]> = { OWNER: ["Owner", "Everything, including domains and people"], ADMIN: ["Administrator", "Runs assessments and answers data protection questions"], ANALYST: ["Analyst", "Works on findings"], VIEWER: ["Viewer", "Can look, cannot change"] };
export default function Team() {
  const { org, me, refresh } = useOrg(), { data, error, reload } = useApi<any[]>("/members"), [msg, setMsg] = useState<{ t: string; bad?: boolean } | null>(null), [sure, setSure] = useState("");
  if (error) return <Notice bad>{error.message}</Notice>;
  if (!data) return <Loading />;
  const own = can(org, "own");
  const act = async (f: () => Promise<unknown>) => { setMsg(null); try { await f(); await reload(); await refresh(); } catch (e) { setMsg({ t: (e as Error).message, bad: true }); } setSure(""); };
  return (
    <><Title note={`${data.length} of ${org.limits.seats} seats used.`}>Team</Title>{msg && <div className="mb-5"><Notice bad={msg.bad}>{msg.t}</Notice></div>}
      <ul className="card divide-y divide-line">{data.map((m) => <li key={m.id} className="flex flex-wrap items-center justify-between gap-4 px-5 py-4"><div className="flex min-w-0 items-center gap-3.5"><span aria-hidden className="grid size-10 shrink-0 place-items-center rounded-full bg-[var(--nav)] font-head text-sm font-semibold text-[var(--bright)]">{initials(m.name)}</span><div className="min-w-0"><p className="font-medium">{m.name}{m.user_id === me.id && " (you)"}</p><p className="break-all text-sm text-soft">{m.email}. Two-step login {m.mfa_enabled ? "on" : "off"}. {ROLES[m.role][1]}.</p></div></div>
        {own ? <div className="flex flex-wrap items-center gap-2"><select aria-label={`Role for ${m.name}`} className="field w-auto" value={m.role} onChange={(e) => act(() => api(`/members/${m.id}`, "PATCH", { role: e.target.value }))}>{Object.entries(ROLES).map(([k, [n]]) => <option key={k} value={k}>{n}</option>)}</select><button className="btn2" onClick={() => (sure === m.id ? act(() => api(`/members/${m.id}`, "DELETE")) : setSure(m.id))}>{sure === m.id ? "Press again to remove" : "Remove"}</button></div> : <span>{ROLES[m.role][0]}</span>}</li>)}</ul>
      {own && data.length < org.limits.seats && <section className="card mt-8 p-5 sm:p-7"><h2 className="mb-4">Invite someone</h2><Form button="Send invitation" className="max-w-lg space-y-4" onSend={async (f) => { await api("/members", "POST", f); setMsg({ t: `Invitation sent to ${f.email}. It works for 3 days.` }); }}><Field label="Email" name="email" type="email" required /><label className="block"><span className="mb-1.5 block font-medium">Role</span><select name="role" className="field" defaultValue="ANALYST">{Object.entries(ROLES).map(([k, [n, d]]) => <option key={k} value={k}>{n}. {d}</option>)}</select></label></Form></section>}</>
  );
}
