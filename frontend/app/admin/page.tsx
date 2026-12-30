"use client";
import Link from "next/link";
import { useState } from "react";
import { Loading, Notice, Title } from "@/components/ui";
import { api, RUN, useApi, whenTime } from "@/lib/api";

export default function Admin() {
  const o = useApi("/admin/overview"), orgs = useApi<any[]>("/admin/organisations"), runs = useApi<any[]>("/admin/assessments"), log = useApi<any[]>("/admin/audit-log"), [msg, setMsg] = useState("");
  const edit = async (id: string, body: object) => { setMsg(""); try { await api(`/admin/organisations/${id}`, "PATCH", body); await orgs.reload(); } catch (e) { setMsg((e as Error).message); } };
  return (
    <main className="mx-auto max-w-6xl px-4 py-8 sm:px-8"><p className="mb-6"><Link className="link" href="/app">Back to Sentriq</Link></p><Title note="Customer findings are never shown here.">Platform admin</Title>
      {o.error ? <><Notice bad>{o.error.message}</Notice><Link href="/app/settings?tab=security" className="btn mt-5">Open settings</Link></> : !o.data ? <Loading /> : <><dl className="card grid grid-cols-2 gap-6 p-6 md:grid-cols-4">{[["Users", o.data.users], ["Organisations", o.data.organisations], ["Verified domains", o.data.verified_domains], ["Assessments complete", o.data.assessments.COMPLETED], ["Running or waiting", o.data.assessments.RUNNING + o.data.assessments.QUEUED], ["Did not finish", o.data.assessments.FAILED], ["Jobs in queue", o.data.health.jobs_waiting ?? "-"], ["Queue", o.data.health.queue ? "Working" : "Down"]].map(([k, v]) => <div key={k}><dt className="text-soft">{k}</dt><dd className="font-head text-3xl font-semibold">{v}</dd></div>)}</dl>{msg && <Notice bad>{msg}</Notice>}
        <h2 className="mb-4 mt-10">Organisations</h2><ul className="card divide-y divide-line">{orgs.data?.map((x) => <li key={x.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3"><span><b>{x.name}</b> <span className="text-soft">{x.members} members{!x.is_active && ", suspended"}</span></span><span className="flex gap-2"><select aria-label={`Plan for ${x.name}`} className="field w-auto" value={x.plan} onChange={(e) => edit(x.id, { plan: e.target.value })}>{["free", "starter", "business", "professional"].map((p) => <option key={p}>{p}</option>)}</select><button className="btn2" onClick={() => edit(x.id, { is_active: !x.is_active })}>{x.is_active ? "Suspend" : "Restore"}</button></span></li>)}</ul>
        <h2 className="mb-4 mt-10">Assessments</h2><ul className="card divide-y divide-line">{runs.data?.slice(0, 20).map((a) => <li key={a.id} className="px-5 py-3"><b className="break-all">{a.domain}</b> <span className="text-soft">{a.organisation}, {whenTime(a.created_at)}. {RUN[a.status]}. {a.error}</span></li>)}</ul>
        <h2 className="mb-4 mt-10">Audit log</h2><ul className="card divide-y divide-line">{log.data?.slice(0, 50).map((a) => <li key={a.id} className="break-words px-5 py-2.5"><span className="text-soft">{whenTime(a.created_at)}, {a.user ?? "Sentriq"}: </span>{a.action} {a.target}</li>)}</ul></>}</main>
  );
}
