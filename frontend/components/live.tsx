"use client";
import { useEffect, useRef, useState } from "react";
import { Icon } from "@/components/dash";
import { Watch } from "@/components/ui";
import { AREAS } from "@/lib/api";

export type Line = { ms: number; area: string; kind: string; text: string };
const ORDER = ["email", "dns", "website", "exposure"];
const DOING: Record<string, string> = { email: "Checking your email", dns: "Checking your domain", website: "Checking your website", exposure: "Looking for exposed files" };
const KIND: Record<string, [string, string, string]> = {
  pass: ["check", "text-[#6ce1cf]", "Good"], fail: ["findings", "text-[#ffb68a]", "To fix"], unknown: ["help", "text-[#c5d2da]", "Not known"], not_applicable: ["help", "text-[#c5d2da]", "Does not apply"],
};
const clock = (ms: number) => `${Math.floor(ms / 60000)}:${String(Math.floor(ms / 1000) % 60).padStart(2, "0")}`;

/** Every line is something the scanner really did. Nothing here is staged. */
export function LogLines({ log, waiting, follow }: { log: Line[]; waiting?: string; follow?: boolean }) {
  const box = useRef<HTMLDivElement>(null), stick = useRef(true);
  useEffect(() => { if (follow && stick.current && box.current) box.current.scrollTop = box.current.scrollHeight; }, [log.length, waiting, follow]);
  return (
    <div ref={box} tabIndex={0} role="region" aria-label="What Sentriq did" onScroll={(e) => { const b = e.currentTarget; stick.current = b.scrollHeight - b.scrollTop - b.clientHeight < 40; }} className="h-72 overflow-y-auto rounded-2xl bg-[#0a141e] p-4 font-mono text-[.74rem] leading-5 sm:text-[.82rem] sm:leading-6 text-[#d5e0e6] ring-1 ring-white/10 sm:p-5">
      <ol>{log.map((l, i) => { const k = KIND[l.kind]; return (
        <li key={i} className={`log-line grid grid-cols-[2.6rem_1.25rem_1fr] items-start gap-x-2 ${k ? "py-0.5 font-medium" : "text-[#a9bac5]"}`}><span className="tabular-nums text-[#8ba0ad]">{clock(l.ms)}</span>
          {k ? <Icon name={k[0]} className={`mt-1 size-4 ${k[1]}`} /> : <span aria-hidden className="text-center text-[#8ba0ad]">&middot;</span>}<span className={`min-w-0 break-words ${k ? k[1] : ""}`}>{k && <span className="sr-only">{k[2]}: </span>}{l.text}</span></li>); })}</ol>
      {waiting && <p className="mt-1 flex items-center gap-2 pl-[3.1rem] text-white"><span aria-hidden className="cursor" />{waiting}</p>}
    </div>
  );
}

/** New lines arrive in groups. Show them one after another, faster when there is more to catch up on. */
function useSteady(all: Line[]) {
  const [n, setN] = useState(0), left = all.length - n;
  useEffect(() => { if (left <= 0) return; const t = setTimeout(() => setN((x) => x + Math.max(1, Math.ceil(left / 14))), 70); return () => clearTimeout(t); }, [left, n]);
  return all.slice(0, n);
}

export function LiveCheck({ a, finished, onDone }: { a: any; finished: boolean; onDone: () => void }) {
  const all: Line[] = a.log ?? [], log = useSteady(all), done = finished && log.length === all.length;
  const leave = useRef(onDone); leave.current = onDone;
  useEffect(() => { if (!done) return; const t = setTimeout(() => leave.current(), 2200); return () => clearTimeout(t); }, [done]);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => { if (done) return; const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t); }, [done]);
  const state = (m: string) => a.modules.find((x: any) => x.module === m)?.status ?? "QUEUED";
  const over = (m: string) => done || ["COMPLETED", "FAILED"].includes(state(m));
  const current = ORDER.find((m) => state(m) === "RUNNING") ?? (ORDER.every(over) ? "privacy" : null);
  // An area we could not look at must never read as "nothing to fix".
  const verdict = (m: string) => {
    const k = all.filter((l) => l.area === m && l.kind !== "step").map((l) => l.kind), n = k.filter((x) => x === "fail").length;
    if (n) return `${n} to fix`;
    if (!k.includes("pass")) return k.includes("not_applicable") && !k.includes("unknown") ? "Does not apply" : "Could not check";
    return k.includes("unknown") ? "Partly checked" : "Nothing to fix";
  };
  const fixes = (m: string) => log.filter((l) => l.area === m && l.kind === "fail").length;
  const total = ORDER.reduce((n, m) => n + fixes(m), 0);
  const seconds = Math.max(0, Math.round(((done && a.completed_at ? Date.parse(a.completed_at) : now) - Date.parse(a.created_at)) / 1000));
  const doing = done ? "All done" : current === "privacy" ? "Working out your score" : current ? DOING[current] : "Getting ready";
  const filled = Object.fromEntries([...ORDER.map((m) => [m, { score: over(m) ? 100 : 0 }]), ["privacy", { score: done ? 100 : 0 }]]);
  return (
    <div className="mx-auto max-w-4xl text-center">
      <h1 className="break-words text-3xl sm:text-4xl">Checking {a.domain}</h1><p className="mt-2 text-soft">You can leave this page and come back. The check keeps going.</p>
      <section className="stage relative mt-7 overflow-hidden rounded-3xl p-4 text-white sm:p-7">
        <div className="live relative mx-auto w-56 sm:w-64" data-run={done ? "" : current ?? ""}>
          <div aria-hidden className="absolute left-[45.9%] top-[45.9%] size-[150%] -translate-x-1/2 -translate-y-1/2"><div className="rings absolute inset-0 rounded-full" />{!done && <div className="radar absolute inset-0 rounded-full" />}</div>
          <Watch scores={filled} track="#28465a" fill="var(--bright)" className="relative w-full" />
          <p className="absolute left-[45.9%] top-[45.9%] -translate-x-1/2 -translate-y-1/2 font-head text-3xl font-semibold tabular-nums"><span className="sr-only">Time so far: </span>{seconds < 100 ? `${seconds}s` : clock(seconds * 1000)}</p>
        </div>
        <p role="status" className="relative mt-6 font-head text-xl font-semibold sm:text-2xl">{doing}</p>
        <p className="relative mt-1 min-h-6 text-[#c9d6de]">{done ? (total ? `${total} ${total === 1 ? "thing" : "things"} to fix. Opening your results.` : "Opening your results.") : `${log.filter((l) => l.kind === "step" && l.area !== "score").length} lookups and requests so far`}</p>
        <ul className="relative mt-6 grid grid-cols-2 gap-2.5 text-left sm:grid-cols-4">{ORDER.map((m) => { const s = state(m), on = m === current && !done; return (
          <li key={m} className={`rounded-xl px-3.5 py-3 ring-1 transition-colors ${on ? "bg-white/10 ring-[var(--bright)]" : "bg-white/5 ring-white/10"}`}><span className="flex items-center gap-2 font-medium"><Icon name={m} className="size-[1.15rem] text-[var(--bright)]" />{m === "dns" ? "DNS" : AREAS[m]}</span>
            <span className="mt-1 block text-sm text-[#c9d6de]">{s === "FAILED" ? "Did not finish" : over(m) ? verdict(m) : on ? "Checking now" : "Up next"}</span></li>); })}</ul>
        <div className="relative mt-4 text-left"><LogLines log={log} follow waiting={done ? undefined : log.length ? "Working" : "Waiting for the scanner"} /></div>
      </section>
    </div>
  );
}
