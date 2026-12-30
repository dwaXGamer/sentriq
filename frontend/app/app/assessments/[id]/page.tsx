"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Icon } from "@/components/dash";
import { LiveCheck, LogLines } from "@/components/live";
import { Plain, What } from "@/components/explain";
import { Evidence, Loading, Notice, ScoreRows, Severity, Title, Watch } from "@/components/ui";
import { api, AREAS, RUN, useApi, whenTime } from "@/lib/api";

const RANK = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFORMATIONAL"];
export default function Detail() {
  const { id } = useParams<{ id: string }>(), { data: a, error, reload } = useApi(`/assessments/${id}`);
  const [msg, setMsg] = useState(""), [busy, setBusy] = useState(false);
  const active = a && ["QUEUED", "RUNNING"].includes(a.status);
  useEffect(() => { if (!active) return; const t = setInterval(reload, 600); return () => clearInterval(t); }, [active, reload]);
  // Someone who watched the check sees it finish before the results open.
  const [live, setLive] = useState(false);
  useEffect(() => { if (active) setLive(true); }, [active]);
  if (!a) return error ? <Notice bad>{error.message}</Notice> : <Loading />;
  const pdf = async () => {
    setBusy(true); setMsg("");
    try { const url = URL.createObjectURL(await api<Blob>(`/assessments/${id}/report.pdf`)); const l = document.createElement("a"); l.href = url; l.download = `sentriq-${a.domain}.pdf`; l.click(); setTimeout(() => URL.revokeObjectURL(url), 5000); }
    catch (e) { setMsg((e as Error).message); } finally { setBusy(false); }
  };
  if (active || (live && a.score)) return <LiveCheck a={a} finished={!active} onDone={() => { setLive(false); scrollTo(0, 0); }} />;
  if (!a.score) return <><Title note={whenTime(a.created_at)}>{a.domain}</Title><Notice bad>{a.error ?? "The assessment did not finish."}</Notice><Link href="/app/domains" className="btn mt-5">Back to domains</Link></>;
  const pick = (o: string) => a.results.filter((r: any) => r.outcome === o);
  const fails = pick("FAIL").sort((x: any, y: any) => RANK.indexOf(x.severity) - RANK.indexOf(y.severity));
  const lost = Object.entries(a.score.categories as Record<string, any>).flatMap(([k, c]) => (c.deductions ?? []).map((d: any) => ({ ...d, area: AREAS[k] })));
  const small = (rows: any[]) => <ul className="space-y-3 pt-4">{rows.map((r) => <li key={r.check_id + r.asset}><b>{r.title}</b><What id={r.check_id} /><p className="text-soft">{r.explanation}</p></li>)}</ul>;
  return (
    <><Title note={`${whenTime(a.created_at)}. ${RUN[a.status]}.`} action={<button className="btn" onClick={pdf} disabled={busy}><Icon name="download" className="size-4" />{busy ? "Preparing" : "Download PDF report"}</button>}>{a.domain}</Title>{msg && <Notice bad>{msg}</Notice>}{a.score.overall === null && <div className="mb-5"><Notice>Some checks could not finish, so there is no overall score. See the reasons under Could not check.</Notice></div>}
      <section className="card grid items-center gap-8 p-5 sm:p-8 md:grid-cols-[13rem_1fr] md:gap-12"><div className="relative mx-auto w-52"><Watch scores={a.score.categories} overall={a.score.overall} className="w-full" /><p className="absolute left-[45.9%] top-[45.9%] -translate-x-1/2 -translate-y-1/2 font-head text-4xl font-semibold"><span className="sr-only">Overall score </span>{a.score.overall === null ? "-" : Math.round(a.score.overall)}</p></div><ScoreRows scores={a.score.categories} bars help={(k) => <What id={k} />} /></section>
      <section className="mt-10"><h2 className="mb-4">{fails.length ? `${fails.length} ${fails.length === 1 ? "thing" : "things"} to fix` : "Nothing to fix in the checks we ran"}</h2><div className="space-y-4">{fails.map((r: any) => <article key={r.check_id + r.asset} className="card space-y-3 p-5"><div className="flex flex-wrap items-center gap-3"><Severity value={r.severity} /><h3>{r.title}</h3><What id={r.check_id} /></div><Plain id={r.check_id} /><p>{r.explanation}</p><p><b>How to fix it:</b> {r.remediation}</p><Evidence data={r.evidence} /></article>)}</div></section>
      <div className="card mt-8 divide-y divide-line px-5">
        {!!pick("UNKNOWN").length && <details className="py-4" open><summary className="font-medium">Could not check ({pick("UNKNOWN").length}). These did not affect the score</summary>{small(pick("UNKNOWN"))}</details>}
        <details className="py-4"><summary className="font-medium">Passed ({pick("PASS").length})</summary>{small(pick("PASS"))}</details>
        {!!pick("NOT_APPLICABLE").length && <details className="py-4"><summary className="font-medium">Does not apply ({pick("NOT_APPLICABLE").length})</summary>{small(pick("NOT_APPLICABLE"))}</details>}
        {!!a.log?.length && <details className="py-4"><summary className="font-medium">What Sentriq did, step by step ({a.log.length} lines)</summary><div className="pt-4"><LogLines log={a.log} /></div></details>}
        <details className="py-4"><summary className="font-medium">How the score was worked out</summary><div className="space-y-3 pt-4"><p>Each area starts at 100 and loses points for each problem. Related problems count once. An area needs at least half its checks to finish before it gets a score. The overall score is a weighted average of the areas we measured, and stays at 49 or below while a critical problem is open. If we could not read the website, there is no overall score.</p>{lost.length > 0 && <ul>{lost.map((d: any) => <li key={d.check_id} className="flex justify-between gap-4 border-b border-line py-2"><span>{d.title} <span className="text-soft">({d.area})</span></span><span className="shrink-0 tabular-nums">{d.points} points</span></li>)}</ul>}<p className="text-sm text-soft">Method version {a.score.version}.</p></div></details>
        <details className="py-4"><summary className="font-medium">What was in scope</summary><p className="pt-4">{a.scope.hosts.join(" and ")} on ports {a.scope.ports.join(" and ")}, using {a.scope.methods.join(", ")}. We did not log in, try passwords, exploit anything or look at other subdomains.</p></details>
      </div></>
  );
}
