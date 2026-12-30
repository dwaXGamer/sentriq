"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { History, Icon, Tile } from "@/components/dash";
import { useApp, What } from "@/components/explain";
import { Loading, Notice, ScoreRows, Severity, Title, Watch } from "@/components/ui";
import { api, AREAS, useApi, when, whenTime } from "@/lib/api";
import { can, useOrg } from "@/lib/org";

const LEVELS = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFORMATIONAL"];
export default function Overview() {
  const { org, me } = useOrg(), { prefs, termFor } = useApp(), router = useRouter();
  const domains = useApi<any[]>("/domains"), runs = useApi<any[]>("/assessments"), team = useApi<any[]>("/members"), review = useApi<any[]>("/compliance/assessments"), watch = useApi<any[]>("/monitoring/configurations");
  const finds = useApi<any[]>("/findings?status=OPEN&status=REOPENED&status=ACKNOWLEDGED&status=IN_PROGRESS");
  const [picked, setPicked] = useState(""), [busy, setBusy] = useState(false), [msg, setMsg] = useState("");
  const domain = domains.data?.find((d) => d.id === picked) ?? domains.data?.find((d) => d.score !== null) ?? domains.data?.[0];
  const done = runs.data?.filter((r) => r.domain_id === domain?.id && r.score) ?? [], last = done[0], before = done[1];
  const detail = useApi(last ? `/assessments/${last.id}` : null);
  const error = domains.error ?? runs.error ?? finds.error;
  if (error) return <Notice bad>{error.message}</Notice>;
  if (!domains.data || !runs.data || !finds.data) return <Loading />;
  if (!domain) return <><Title note="Add your website's domain, prove it is yours, and run the first assessment.">Welcome to Sentriq</Title>{can(org, "own") ? <Link href="/app/domains" className="btn">Add your domain</Link> : <Notice>Ask your organisation's owner to add a domain.</Notice>}</>;
  if (!last) return <><Title note={`${domain.name} has no results yet.`}>Overview</Title><Link href="/app/domains" className="btn">{domain.status === "VERIFIED" ? "Run the first assessment" : "Verify your domain"}</Link></>;

  const run = async () => { setBusy(true); setMsg(""); try { const a = await api("/assessments", "POST", { domain_id: domain.id }); router.push(`/app/assessments/${a.id}`); } catch (e) { setMsg((e as Error).message); setBusy(false); } };
  const now = last.score.overall, change = before?.score.overall != null && now != null ? Math.round(now) - Math.round(before.score.overall) : null;
  const moved = now === null ? "Some checks could not finish, so there is no overall score this time." : change === null ? "This is your first score. Run another assessment later to see it move." : change === 0 ? "No change since the last assessment." : `${change > 0 ? "Up" : "Down"} ${Math.abs(change)} since the last assessment.`;
  const list = finds.data.filter((f) => f.domain_id === domain.id);
  const levels = LEVELS.map((l) => [l, list.filter((f) => f.severity === l).length] as const).filter(([, n]) => n);
  const lost: Record<string, number> = Object.fromEntries(Object.values(last.score.categories as Record<string, any>).flatMap((c) => (c.deductions ?? []).map((d: any) => [d.check_id, d.points])));
  const results: any[] = detail.data?.id === last.id ? detail.data.results : [], count = (o: string) => results.filter((r) => r.outcome === o).length;
  const ran = count("PASS") + count("FAIL"), missed = count("UNKNOWN");
  const ends = results.map((r) => r.evidence?.expires as string | undefined).filter(Boolean).sort()[0];
  const days = ends ? Math.ceil((+new Date(ends) - Date.now()) / 864e5) : null;
  const c = review.data?.[0], answered = c ? c.framework.controls.filter((x: any) => c.responses[x.id]).length : 0;
  const points = done.filter((r) => r.score.overall !== null).slice(0, 12).reverse().map((r) => ({ id: r.id, at: r.created_at, score: r.score.overall }));
  const steps: [boolean, string, string, string][] = [
    [!!c?.completed_at, "Answer the data protection questions", c ? `${answered} of ${c.framework.controls.length} answered` : "22 plain questions, stop any time", "/app/privacy"],
    [!!watch.data?.some((w) => w.is_active), "Let Sentriq keep watch", "Repeat the checks on a schedule", "/app/monitoring"],
    [me.mfa_enabled, "Turn on two-step login", "Keeps your results private if a password leaks", "/app/settings?tab=security"],
    [(team.data?.length ?? 0) > 1, "Invite someone who can help", "Your IT person or a colleague", "/app/team"]];
  const left = prefs.hidden.includes("setup") ? 0 : steps.filter(([ok]) => !ok).length;
  return (
    <>
      <Title note={<>{domain.name}, assessed {whenTime(last.created_at)}</>} action={<div className="flex flex-wrap gap-3">{domains.data.length > 1 && <select aria-label="Domain" className="field w-auto max-w-60" value={domain.id} onChange={(e) => setPicked(e.target.value)}>{domains.data.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select>}{domain.status === "VERIFIED" && can(org, "assess") && <button className="btn" disabled={busy} onClick={run}><Icon name="refresh" className="size-4" />{busy ? "Starting" : "Check again"}</button>}<Link href="/app/settings?tab=look" className="btn2" aria-label="Customise this page" title="Customise this page"><Icon name="look" /></Link></div>}>{org.name}</Title>
      {msg && <div className="mb-5"><Notice bad>{msg}</Notice></div>}
      <section aria-label="Security score" className="grid overflow-hidden rounded-2xl border border-line md:grid-cols-[2fr_3fr]">
        <div className="flex flex-col items-center justify-center bg-midnight p-6 text-white sm:p-8">
          <div className="relative w-full max-w-60"><Watch scores={last.score.categories} overall={last.score.overall} track="#28465a" fill="var(--bright)" className="draw w-full" />
            <p className="absolute left-[45.9%] top-[45.9%] -translate-x-1/2 -translate-y-1/2 font-head text-5xl font-semibold tabular-nums"><span className="sr-only">Overall score </span>{now === null ? "-" : Math.round(now)}</p></div>
          <p className="mt-5 max-w-[30ch] text-center text-[#c9d6de]">{moved}</p>
        </div>
        <div className="bg-card p-5 sm:p-8"><h2 className="mb-2">Score by area</h2><ScoreRows scores={last.score.categories} bars help={(k) => <What id={k} />} />
          <p className="mt-3 text-sm text-soft">A high score does not mean completely secure. <Link className="link" href={`/app/assessments/${last.id}`}>See how it was worked out</Link></p></div>
      </section>
      {!prefs.hidden.includes("glance") && <section aria-label="At a glance" className="mt-4 grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <Tile icon="findings" label="Open problems" value={list.length} href="/app/findings" note={levels.length ? levels.map(([l, n]) => `${n} ${l.toLowerCase()}`).join(", ") : "None in the checks we ran"} />
        <Tile icon="assessments" label="Checks passed" value={ran ? <>{count("PASS")}<span className="text-base text-soft sm:text-lg"> of {ran}</span></> : "-"} href={`/app/assessments/${last.id}`} note={missed ? `${missed} more could not finish` : "Every check finished"} />
        <Tile icon="certificate" label="Certificate" value={days === null ? "-" : days < 0 ? "Expired" : `${days} ${days === 1 ? "day" : "days"}`} href={`/app/assessments/${last.id}`} note={ends ? `Runs out ${when(ends)}` : "No date found"} />
        <Tile icon="privacy" label="Data protection" value={c ? <>{answered}<span className="text-lg text-soft"> of {c.framework.controls.length}</span></> : "Not started"} href="/app/privacy" note={c ? "Questions answered" : "22 plain questions"} />
      </section>}
      <div className={`mt-10 grid items-start gap-10 ${left ? "xl:grid-cols-[3fr_2fr] xl:gap-8" : ""}`}>
        <section><div className="mb-4 flex items-baseline justify-between gap-4"><h2>Fix these first</h2>{!!list.length && <Link href="/app/findings" className="link">All {list.length} findings</Link>}</div>
          {list.length ? <ul className="card divide-y divide-line">{list.slice(0, 5).map((f) => <li key={f.id} className="flex items-center gap-1 pr-4"><Link href={`/app/findings?open=${f.id}`} className="flex min-w-0 flex-1 items-center gap-4 py-3.5 pl-5 pr-1 hover:text-accent"><Icon name={f.category} className="hidden text-accent sm:block" /><span className="min-w-0 flex-1"><span className="block font-medium">{f.title}</span><span className="text-sm text-soft">{AREAS[f.category]}{lost[f.check_id] ? `, costs ${lost[f.check_id]} points there` : ""}</span>{prefs.explain && termFor(f.check_id) && <span className="mt-1 block text-sm text-ink">{termFor(f.check_id)!.what}</span>}</span><Severity value={f.severity} /></Link><What id={f.check_id} /></li>)}</ul> : <Notice>No open problems in the checks we ran.</Notice>}</section>
        {!!left && <section><h2 className="mb-4">Finish setting up</h2>
          <ul className="card divide-y divide-line">{steps.map(([ok, t, d, href]) => <li key={href}><Link href={href} className="flex items-start gap-3.5 px-5 py-3.5 hover:text-accent"><span className={`mt-0.5 grid size-5 shrink-0 place-items-center rounded-full border ${ok ? "border-accent bg-accent text-on-accent" : "border-[#8396a4]"}`}>{ok && <Icon name="check" className="size-3.5" />}</span><span><span className={ok ? "text-soft" : "font-medium"}>{t}{ok && <span className="sr-only"> (done)</span>}</span>{!ok && <span className="block text-sm text-soft">{d}</span>}</span></Link></li>)}</ul></section>}
      </div>
      {!prefs.hidden.includes("history") && <section className="mt-10"><h2 className="mb-4">Score over time</h2>
        <div className="card p-5">{points.length > 1 ? <History points={points} /> : <p className="text-soft">Your score line starts after the second assessment. Fix something above, then check again.</p>}</div></section>}
    </>
  );
}
