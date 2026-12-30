"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Icon } from "@/components/dash";
import { TermBody, useApp } from "@/components/explain";
import { Loading, Notice, Title } from "@/components/ui";
import { useApi } from "@/lib/api";

const GROUPS = [["area", "The five areas"], ["email", "Email words"], ["dns", "Domain words"], ["website", "Website words"], ["sentriq", "Words Sentriq uses"]];
const RESULT: Record<string, [string, string]> = { FAIL: ["To fix", "bg-high text-white"], UNKNOWN: ["Could not check", "border border-line"], PASS: ["Yours is fine", "bg-accent text-on-accent"] };

export default function Guide() {
  const { terms } = useApp(), [q, setQ] = useState(""), [open, setOpen] = useState<string | null>(null);
  const runs = useApi<any[]>("/assessments"), last = runs.data?.find((r) => r.score), detail = useApi(last ? `/assessments/${last.id}` : null);
  useEffect(() => { const go = () => setOpen(location.hash.slice(1) || null); go(); addEventListener("hashchange", go); return () => removeEventListener("hashchange", go); }, []);
  useEffect(() => { if (terms.length && location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView({ block: "center" }); }, [terms.length]);
  if (!terms.length) return <Loading />;
  const mine = (checks: string[]) => {
    const got = (detail.data?.results ?? []).filter((r: any) => checks.some((c) => r.check_id === c || r.check_id.startsWith(`${c}.`))).map((r: any) => r.outcome);
    return ["FAIL", "UNKNOWN", "PASS"].find((o) => got.includes(o));
  };
  const s = q.trim().toLowerCase(), hits = terms.filter((t) => !s || [t.name, t.full, t.what, t.why].some((x) => x?.toLowerCase().includes(s)));
  return (
    <><Title note={`Every technical word in Sentriq, in plain English.${last ? ` The labels show your latest result for ${last.domain}.` : ""}`}>Guide</Title>
      <label className="relative mb-8 block max-w-md"><span className="sr-only">Find a word</span><Icon name="search" className="absolute left-3 top-3 text-soft" /><input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Find a word, for example DKIM" className="field !pl-11" /></label>
      {!hits.length && <Notice>No match. Try a shorter word.</Notice>}
      <div className="space-y-10">{GROUPS.map(([g, title]) => { const rows = hits.filter((t) => t.group === g); return !!rows.length && (
        <section key={g}><h2 className="mb-4">{title}</h2><ul className="card divide-y divide-line">{rows.map((t) => { const r = mine(t.checks); return (
          <li key={t.id} id={t.id}><button aria-expanded={open === t.id} onClick={() => setOpen(open === t.id ? null : t.id)} className="flex w-full flex-wrap items-center gap-x-4 gap-y-1.5 px-5 py-4 text-left hover:text-accent"><span className="min-w-0 flex-1"><span className="font-head font-semibold">{t.name}</span><span className="block text-soft">{t.what}</span></span>{r && <span className={`rounded-full px-3 py-1 text-sm font-medium ${RESULT[r][1]}`}>{RESULT[r][0]}</span>}</button>
            {open === t.id && <div className="max-w-3xl px-5 pb-6">{t.full && <p className="text-soft">Short for {t.full}</p>}<TermBody t={t} short />{r === "FAIL" && <Link href="/app/findings" className="btn mt-6">See how to fix yours</Link>}</div>}</li>); })}</ul></section>); })}</div></>
  );
}
