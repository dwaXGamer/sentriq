"use client";
import { useEffect, useState } from "react";
import { Icon } from "@/components/dash";
import { Plain } from "@/components/explain";
import { Copy, Evidence, Loading, Notice, Severity, Title } from "@/components/ui";
import { api, AREAS, STATUS, useApi, when, whenTime } from "@/lib/api";
import { can, useOrg } from "@/lib/org";

/** A ready message for the person who will do the work. */
const ask = (f: any) => `Hello. Sentriq checked ${f.domain} and found something to fix.\n\nProblem: ${f.title}\nWhy: ${f.description}\nWhat to do: ${f.remediation}\nWhere: ${f.asset}\n\nPlease tell me when it is done so I can check again.`;

function save(rows: any[]) {
  // A leading quote stops spreadsheets from running text as a formula.
  const cell = (v: unknown) => { const s = String(v ?? ""); return `"${(/^[=+\-@\t\r]/.test(s) ? `'${s}` : s).replaceAll('"', '""')}"`; };
  const lines = [["Problem", "Severity", "Status", "Area", "Domain", "What it means", "How to fix it", "First seen", "Target date"], ...rows.map((f) => [f.title, f.severity, STATUS[f.status], AREAS[f.category], f.domain, f.description, f.remediation, when(f.first_seen_at), f.due_date ? when(f.due_date) : ""])];
  const url = URL.createObjectURL(new Blob(["\ufeff" + lines.map((l) => l.map(cell).join(",")).join("\r\n")], { type: "text/csv" })), a = document.createElement("a");
  a.href = url; a.download = "sentriq-findings.csv"; a.click(); setTimeout(() => URL.revokeObjectURL(url), 5000);
}

const VIEWS: Record<string, string[]> = { "To do": ["OPEN", "REOPENED", "ACKNOWLEDGED", "IN_PROGRESS"], Fixed: ["RESOLVED"], "Risk accepted": ["ACCEPTED_RISK"] };
const ACTION: Record<string, string> = { VERIFIED_FIXED: "Fixed, confirmed by a new assessment", ASSIGNED: "Person changed", DUE_DATE: "Target date changed", NOTE: "Note" };

function Work({ id, team, onSaved }: { id: string; team: any[]; onSaved: () => void }) {
  const { org } = useOrg(), { data: f, error, setData } = useApi(`/findings/${id}`);
  const [msg, setMsg] = useState(""), [busy, setBusy] = useState(false), [status, setStatus] = useState<string | null>(null);
  if (!f) return error ? <Notice bad>{error.message}</Notice> : <Loading />;
  const edit = can(org, "fix") && f.status !== "RESOLVED";
  const pickStatus = status ?? f.status;
  const states = [f.status, "ACKNOWLEDGED", "IN_PROGRESS", ...(can(org, "assess") ? ["ACCEPTED_RISK"] : [])].filter((s, i, a) => a.indexOf(s) === i);
  return (
    <div className="space-y-5"><Plain id={f.check_id} /><div><h3 className="mb-1">What we found</h3><p className="max-w-[68ch]">{f.description}</p></div><div><h3 className="mb-1">How to fix it</h3><p className="max-w-[68ch]">{f.remediation}</p></div><div className="flex flex-wrap items-center gap-3"><Copy label="Copy a message for your IT person" text={ask(f)} /><a className="btn2" href={`https://wa.me/?text=${encodeURIComponent(ask(f))}`} target="_blank" rel="noreferrer"><Icon name="send" className="size-4" />Send on WhatsApp</a></div>
      <Evidence data={f.evidence} />
      <p className="text-sm text-soft">First seen {when(f.first_seen_at)}, last seen {when(f.last_seen_at)}. Confidence: {f.confidence.toLowerCase()}. {f.references.map((r: string) => <a key={r} className="link" href={r} target="_blank" rel="noreferrer">Read more</a>)}</p>
      {edit && <form className="grid gap-4 border-t border-line pt-5 sm:grid-cols-3" onSubmit={async (e) => {
        e.preventDefault(); const el = e.currentTarget, d = Object.fromEntries(new FormData(el)) as Record<string, string>; setBusy(true); setMsg("");
        const body: Record<string, unknown> = {};
        if (pickStatus !== f.status) body.status = pickStatus;
        if (d.note.trim()) body.note = d.note.trim();
        if ((d.who || null) !== f.assigned_to) body.assigned_to = d.who || null;
        if (d.due !== (f.due_date?.slice(0, 10) ?? "")) body.due_date = d.due ? `${d.due}T12:00:00Z` : null;
        try { setData(await api(`/findings/${id}`, "PATCH", body)); setStatus(null); (el.elements.namedItem("note") as HTMLTextAreaElement).value = ""; setMsg("Saved"); onSaved(); } catch (x) { setMsg((x as Error).message); } finally { setBusy(false); }
      }}>
        <label><span className="mb-1.5 block font-medium">Status</span><select className="field" value={pickStatus} onChange={(e) => setStatus(e.target.value)}>{states.map((s) => <option key={s} value={s}>{STATUS[s]}</option>)}</select></label>
        <label><span className="mb-1.5 block font-medium">Who is fixing it</span><select name="who" className="field" defaultValue={f.assigned_to ?? ""}><option value="">Nobody yet</option>{team.map((m) => <option key={m.user_id} value={m.user_id}>{m.name}</option>)}</select></label>
        <label><span className="mb-1.5 block font-medium">Target date</span><input type="date" name="due" className="field" defaultValue={f.due_date?.slice(0, 10) ?? ""} /></label>
        <label className="sm:col-span-3"><span className="mb-1.5 block font-medium">{pickStatus === "ACCEPTED_RISK" && f.status !== "ACCEPTED_RISK" ? "Why do you accept this risk? (required)" : "Note (optional)"}</span><textarea name="note" rows={2} maxLength={2000} className="field" required={pickStatus === "ACCEPTED_RISK" && f.status !== "ACCEPTED_RISK"} /></label>
        <div className="flex flex-wrap items-center gap-4 sm:col-span-3"><button className="btn" disabled={busy}>Save</button><span role="status">{msg}</span></div>
        <p className="text-sm text-soft sm:col-span-3">Fixed it? Run a new assessment. Sentriq marks it as fixed once the check passes.</p></form>}
      {!!f.history.length && <div className="border-t border-line pt-5"><h3 className="mb-2">History</h3><ul className="space-y-2">{f.history.map((h: any, i: number) => <li key={i}><span className="text-soft">{whenTime(h.created_at)}, {h.user ?? "Sentriq"}: </span>{h.action.split(", ").map((x: string) => ACTION[x] ?? STATUS[x] ?? x).join(", ")}{h.note && `. ${h.note}`}</li>)}</ul></div>}</div>
  );
}

export default function Findings() {
  const [view, setView] = useState("To do"), [open, setOpen] = useState<string | null>(null);
  const { data, error, reload } = useApi<any[]>("/findings"), team = useApi<any[]>("/members");
  useEffect(() => setOpen(new URLSearchParams(location.search).get("open")), []);
  if (error) return <Notice bad>{error.message}</Notice>;
  if (!data) return <Loading />;
  const rows = data.filter((f) => VIEWS[view].includes(f.status));
  return (
    <><Title note="Most serious first. Open one to see the fix, give it to someone or set a date." action={data.length ? <button className="btn2" onClick={() => save(data)}><Icon name="download" className="size-4" />Save as a spreadsheet</button> : undefined}>Findings</Title>
      <div className="mb-5 flex flex-wrap gap-2" role="group" aria-label="Show">{Object.keys(VIEWS).map((v) => <button key={v} aria-pressed={v === view} onClick={() => setView(v)} className={`min-h-11 rounded-lg border px-4 ${v === view ? "border-accent bg-accent font-medium text-on-accent" : "border-line bg-card"}`}>{v} ({data.filter((f) => VIEWS[v].includes(f.status)).length})</button>)}</div>
      {rows.length ? <ul className="card divide-y divide-line">{rows.map((f) => <li key={f.id}><button aria-expanded={open === f.id} onClick={() => setOpen(open === f.id ? null : f.id)} className="flex w-full flex-wrap items-center gap-x-4 gap-y-1 px-5 py-4 text-left"><Icon name={f.category} className="size-5 text-accent" /><Severity value={f.severity} /><span className="min-w-0 flex-1 font-medium">{f.title}</span><span className="w-full text-sm text-soft sm:w-auto">{AREAS[f.category]}, {f.domain}. {STATUS[f.status]}{f.due_date && `, due ${when(f.due_date)}`}</span></button>{open === f.id && <div className="px-5 pb-6 pt-1"><Work id={f.id} team={team.data ?? []} onSaved={reload} /></div>}</li>)}</ul> : <Notice>{data.length ? "Nothing here." : "No findings yet. They appear after your first assessment."}</Notice>}</>
  );
}
