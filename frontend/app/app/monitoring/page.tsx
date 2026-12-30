"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Icon } from "@/components/dash";
import { What } from "@/components/explain";
import { Loading, Notice, Title } from "@/components/ui";
import { api, RUN, useApi, when, whenTime } from "@/lib/api";
import { can, useOrg } from "@/lib/org";

type Run = { id: string; created_at: string; status: string; scheduled: boolean; overall: number | null; worse: number };
type Watch = { id: string | null; domain_id: string; domain: string; verified: boolean; frequency: string | null; is_active: boolean; next_run_at: string | null; note: string | null; runs: Run[] };
type Change = { id: string; domain: string; assessment_id: string | null; kind: string; tone: string; title: string; detail: Record<string, any>; created_at: string; new: boolean };

const SLOTS = 14, EVERY = [["daily", "Every day"], ["weekly", "Every week"], ["monthly", "Every month"]] as const;
const state = (r: Run) => (["COMPLETED", "PARTIAL"].includes(r.status) ? (r.worse ? "worse" : "calm") : r.status === "FAILED" ? "none" : "now");
const SAY: Record<string, string> = { calm: "Nothing got worse", worse: "Something got worse", none: "Did not finish", now: "Checking now" };
const BAR: Record<string, string> = { calm: "h-7 bg-[var(--bright)]", worse: "h-11 bg-[#ffb454]", none: "h-7 border-2 border-[#8fa3b0]", now: "h-7 bg-white/60" };

function until(at: string) {
  const h = (+new Date(at) - Date.now()) / 36e5, d = Math.round(h / 24);
  return h < 0.02 ? "In a moment" : h < 1 ? `In ${Math.ceil(h * 60)} min` : h < 24 ? `In ${Math.round(h)} ${Math.round(h) === 1 ? "hour" : "hours"}` : `In ${d} ${d === 1 ? "day" : "days"}`;
}

function DomainWatch({ start, onRun }: { start: Watch; onRun: () => void }) {
  const { org } = useOrg(), [w, setW] = useState(start), [busy, setBusy] = useState(false), [error, setError] = useState("");
  useEffect(() => setW(start), [start]);
  const plan = org.limits.monitoring as unknown as string[], may = can(org, "assess") && w.verified, runs = w.runs.slice(-SLOTS);
  const save = async (body: { frequency?: string; is_active?: boolean }) => {
    setBusy(true); setError("");
    try {
      setW(w.id ? await api(`/monitoring/configurations/${w.id}`, "PATCH", body) : await api("/monitoring/configurations", "POST", { domain_id: w.domain_id, frequency: body.frequency }));
      onRun();
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  };
  return (
    <section aria-label={`Monitoring for ${w.domain}`} className="overflow-hidden rounded-2xl border border-line">
      <div className="bg-midnight p-5 text-white sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-x-10 gap-y-5">
          <div className="min-w-0"><h2 className="break-all text-2xl">{w.domain}</h2>
            <p className="mt-2 flex items-center gap-2.5 text-[#c9d6de]"><span aria-hidden className={`size-2.5 rounded-full ${w.is_active ? "bg-[var(--bright)] shadow-[0_0_0_5px_rgb(255_255_255/.12)]" : "border-2 border-[#8fa3b0]"}`} />{w.is_active ? "On watch" : "Not on watch"}</p></div>
          <div className="sm:text-right"><p className="text-sm text-[#c9d6de]">Next automatic check</p><p className="mt-0.5 font-head text-3xl font-semibold tracking-tight">{w.next_run_at ? until(w.next_run_at) : "None"}</p>{w.next_run_at && <p className="text-sm text-[#c9d6de]">{whenTime(w.next_run_at)}</p>}</div>
        </div>
        <ol aria-label="Latest checks, oldest first" className="mt-8 grid grid-cols-14 items-end gap-1.5 sm:gap-2">
          {runs.map((r) => { const s = state(r), text = `${whenTime(r.created_at)}. ${SAY[s]}${r.overall === null ? "" : `. Score ${Math.round(r.overall)}`}${r.scheduled ? ". Automatic" : ""}`; return <li key={r.id}><Link href={`/app/assessments/${r.id}`} title={text} aria-label={text} className="flex h-12 items-end rounded focus-visible:outline-white hover:opacity-75"><span className={`block w-full rounded ${BAR[s]}`} /></Link></li>; })}
          {Array.from({ length: SLOTS - runs.length }, (_, i) => <li key={i} aria-hidden className="flex h-12 items-end"><span className="block h-1.5 w-full rounded bg-white/12" /></li>)}
        </ol>
        <p className="mt-4 flex flex-wrap gap-x-6 gap-y-1.5 text-sm text-[#c9d6de]">{runs.length ? (["calm", "worse", "none"] as const).filter((s) => s !== "none" || runs.some((r) => state(r) === s)).map((s) => <span key={s} className="flex items-center gap-2"><span aria-hidden className={`w-3 rounded-sm ${BAR[s].replace(/h-\d+/, s === "worse" ? "h-4" : "h-3")}`} />{SAY[s]}</span>) : "Each check will leave a mark here."}</p>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-x-8 gap-y-4 bg-card p-5 sm:px-8 sm:py-6">
        {!w.verified ? <p>Prove this domain is yours before we can watch it. <Link className="link" href="/app/domains">Go to Domains</Link></p> :
          <div role="group" aria-label={`How often to check ${w.domain}`} className="grid w-full grid-cols-1 gap-2 sm:w-auto sm:grid-cols-3">{EVERY.map(([v, label]) => {
            const on = w.is_active && w.frequency === v, locked = !plan.includes(v);
            return <button key={v} aria-pressed={on} disabled={busy || !may || locked} onClick={() => !on && save({ frequency: v, is_active: true })} className={`flex min-h-12 items-center justify-center gap-2 rounded-lg border px-5 disabled:cursor-not-allowed ${on ? "border-accent bg-accent font-medium text-on-accent" : "border-line hover:border-accent"} ${locked ? "border-dashed text-soft !opacity-100" : ""}`}>{(on || locked) && <Icon name={on ? "check" : "privacy"} className="size-4" />}{label}{locked && <span className="sr-only"> (needs a bigger plan)</span>}</button>;
          })}</div>}
        {w.is_active && may && <button className="btn2" disabled={busy} onClick={() => save({ is_active: false })}>Stop watching</button>}
        {w.verified && plan.length < 3 && <p className="w-full text-sm text-soft">A lock means your plan does not include that schedule.</p>}
        {w.note && !w.is_active && <div className="w-full"><Notice bad>{w.note}</Notice></div>}
        {error && <div className="w-full"><Notice bad>{error}</Notice></div>}
      </div>
    </section>
  );
}

const ICON: Record<string, string> = { problem: "findings", fixed: "check", config: "refresh", score: "activity", paused: "bell" };
const LEAD: Record<string, string> = { problem: "New problem", fixed: "Fixed", config: "Changed", score: "Score", paused: "Stopped" };
const day = (s: string) => (/^\d{4}-\d\d-\d\d$/.test(s) ? when(s) : s);

function Entry({ c, many }: { c: Change; many: boolean }) {
  const href = c.detail.finding_id ? `/app/findings?open=${c.detail.finding_id}` : c.assessment_id ? `/app/assessments/${c.assessment_id}` : "/app/domains";
  const tone = c.tone === "worse" ? "bg-high text-white" : c.tone === "better" ? "bg-accent text-on-accent" : "bg-[var(--track)] text-ink";
  return (
    <li className="flex gap-4 px-5 py-4"><span className={`mt-0.5 grid size-9 shrink-0 place-items-center rounded-full ${tone}`}><Icon name={ICON[c.kind]} className="size-[1.15rem]" /></span>
      <div className="min-w-0 flex-1"><p className="text-sm text-soft">{c.detail.came_back ? "Came back" : LEAD[c.kind]}{many && `, ${c.domain}`}{c.new && <b className="ml-2 rounded bg-accent px-1.5 py-0.5 text-xs font-medium text-on-accent">New</b>}</p>
        <Link href={href} className="font-medium hover:text-accent">{c.title}</Link>
        {c.detail.reason && <p className="mt-1 text-soft">{c.detail.reason}</p>}
        {c.detail.before && <dl className="mt-2.5 grid gap-2 text-sm md:grid-cols-2">{[["Before", c.detail.before], ["Now", c.detail.after]].map(([k, v]) => <div key={k} className="min-w-0 rounded-lg bg-page px-3 py-2"><dt className="text-soft">{k}</dt><dd className="code">{day(v)}</dd></div>)}</dl>}</div>
      <time dateTime={c.created_at} className="hidden shrink-0 text-sm text-soft sm:block">{new Date(c.created_at).toLocaleTimeString("en-ZW", { hour: "2-digit", minute: "2-digit" })}</time></li>
  );
}

export default function Monitoring() {
  const watches = useApi<Watch[]>("/monitoring/configurations"), feed = useApi<Change[]>("/monitoring/changes"), [all, setAll] = useState(false);
  const reload = watches.reload, loaded = !!feed.data;
  useEffect(() => { if (loaded) api("/monitoring/seen", "POST").then(() => dispatchEvent(new Event("sentriq-seen"))).catch(() => {}); }, [loaded]);
  useEffect(() => { const t = setInterval(() => { if (!document.hidden) reload(); }, 30000); return () => clearInterval(t); }, [reload]);
  const error = watches.error ?? feed.error;
  if (error) return <Notice bad>{error.message}</Notice>;
  if (!watches.data || !feed.data) return <Loading />;
  const days: [string, Change[]][] = [];
  for (const c of all ? feed.data : feed.data.slice(0, 12)) { const d = when(c.created_at); if (days.at(-1)?.[0] === d) days.at(-1)![1].push(c); else days.push([d, [c]]); }
  return (
    <><Title note={<>Repeats your checks on a schedule and tells you what changed.<What id="monitoring" /></>} action={<Link href="/app/settings?tab=alerts" className="btn2"><Icon name="bell" className="size-4" />Email choices</Link>}>Monitoring</Title>
      {watches.data.length ? <div className="space-y-5">{watches.data.map((w) => <DomainWatch key={w.domain_id} start={w} onRun={reload} />)}</div> : <Notice>Nothing to watch yet. <Link className="link" href="/app/domains">Add your domain</Link></Notice>}
      <section className="mt-11"><h2>What changed</h2><p className="mb-5 mt-1.5 text-soft">Compared with the last time we could look. Unchanged results are left out.</p>
        {days.length ? <div className="space-y-7">{days.map(([d, list]) => <div key={d}><h3 className="mb-2.5">{d}</h3><ul className="card divide-y divide-line">{list.map((c) => <Entry key={c.id} c={c} many={watches.data!.length > 1} />)}</ul></div>)}
          {!all && feed.data.length > 12 && <button className="btn2" onClick={() => setAll(true)}>Show all {feed.data.length} changes</button>}</div> :
          <div className="card flex items-center gap-5 p-6 sm:p-8"><Icon name="exposure" className="size-9 text-accent" /><p className="max-w-[60ch] text-soft">No changes yet. Your first check is the starting point, and differences found after it will be listed here.</p></div>}</section></>
  );
}
