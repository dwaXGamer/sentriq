"use client";
import Link from "next/link";
import { Icon } from "@/components/dash";
import { Loading, Notice, Title, Watch } from "@/components/ui";
import { RUN, useApi, whenTime } from "@/lib/api";

export default function Assessments() {
  const { data, error } = useApi<any[]>("/assessments");
  if (error) return <Notice bad>{error.message}</Notice>;
  if (!data) return <Loading />;
  return (
    <><Title note="Every check you have run, newest first." action={<Link href="/app/domains" className="btn"><Icon name="plus" className="size-4" />New assessment</Link>}>Assessments</Title>
      {data.length ? <ul className="card divide-y divide-line">{data.map((a, i) => { const old = data.slice(i + 1).find((b) => b.domain_id === a.domain_id && b.score?.overall != null), diff = old && a.score?.overall != null ? Math.round(a.score.overall) - Math.round(old.score.overall) : null; return <li key={a.id}><Link href={`/app/assessments/${a.id}`} className="flex items-center gap-4 px-5 py-4 hover:text-accent">{a.score ? <Watch scores={a.score.categories} overall={a.score.overall} className="size-11 shrink-0" /> : <span className="size-11 shrink-0" />}<span className="min-w-0 flex-1"><span className="block break-all font-medium">{a.domain}</span><span className="text-sm text-soft">{whenTime(a.created_at)}. {RUN[a.status]}{a.scheduled && ". Automatic"}</span></span>{diff !== null && <span className="hidden text-sm text-soft sm:block">{diff === 0 ? "No change" : `${diff > 0 ? "Up" : "Down"} ${Math.abs(diff)}`}</span>}<span className="font-head text-2xl font-semibold tabular-nums">{a.score?.overall == null ? "-" : Math.round(a.score.overall)}</span></Link></li>; })}</ul> : <Notice>No assessments yet. Verify a domain to run the first one.</Notice>}</>
  );
}
