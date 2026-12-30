"use client";
import { preload } from "react-dom";
import { useId, useState, type FormEvent, type ReactNode } from "react";
import { Icon, Meter } from "@/components/dash";
import { AREAS } from "@/lib/api";

const SEV: Record<string, string> = { CRITICAL: "bg-critical", HIGH: "bg-high", MEDIUM: "bg-medium", LOW: "bg-low", INFORMATIONAL: "bg-informational" };
export const Severity = ({ value }: { value: string }) => (
  <span className={`${SEV[value]} inline-block shrink-0 rounded px-2 py-0.5 text-xs font-medium text-white`}>{value[0] + value.slice(1).toLowerCase()}</span>
);

export const Notice = ({ children, bad }: { children: ReactNode; bad?: boolean }) => (
  <p role={bad ? "alert" : "status"} className={`rounded-lg border-l-4 bg-card px-4 py-3 ${bad ? "border-critical" : "border-accent"}`}>{children}</p>
);

export const Loading = () => <p role="status" className="text-soft">Loading</p>;

export function Title({ children, note, action }: { children: ReactNode; note?: ReactNode; action?: ReactNode }) {
  return (
    <header className="mb-7 flex flex-wrap items-end justify-between gap-4">
      <div><h1>{children}</h1>{note && <p className="mt-2 max-w-[62ch] text-soft">{note}</p>}</div>{action}
    </header>
  );
}

export function Field({ label, hint, ...p }: { label: string; hint?: string } & React.InputHTMLAttributes<HTMLInputElement>) {
  const id = useId(), [shown, setShown] = useState(false), secret = p.type === "password";
  return (
    <div><label htmlFor={id} className="mb-1.5 block font-medium">{label}</label>
      <div className="relative"><input id={id} className={`field ${secret ? "pr-12" : ""}`} aria-describedby={hint ? `${id}-hint` : undefined} {...p} type={secret && shown ? "text" : p.type} />
        {secret && <button type="button" onClick={() => setShown(!shown)} aria-label={shown ? "Hide password" : "Show password"} className="absolute inset-y-0 right-0 grid w-12 place-items-center text-soft hover:text-ink">
          <svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12Z" /><circle cx="12" cy="12" r="2.8" />{shown && <path d="m4 20 16-16" />}</svg></button>}</div>
      {hint && <p id={`${id}-hint`} className="mt-1 text-sm text-soft">{hint}</p>}</div>
  );
}

/** A form that shows its own errors and cannot be sent twice. */
export function Form({ onSend, button, children, className = "space-y-4" }: { onSend: (d: Record<string, string>) => Promise<unknown>; button: string; children: ReactNode; className?: string }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true); setError("");
    try { await onSend(Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>); }
    catch (x) { setError((x as Error).message); }
    finally { setBusy(false); }
  }
  return <form onSubmit={submit} className={className}>{children}{error && <Notice bad>{error}</Notice>}<button className="btn" disabled={busy}>{busy ? "Please wait" : button}</button></form>;
}

const RING = ["email", "website", "dns", "exposure"];
const point = (deg: number, r = 20) => [30 + r * Math.cos((deg * Math.PI) / 180), 30 + r * Math.sin((deg * Math.PI) / 180)].map((n) => n.toFixed(2)).join(" ");
type Scores = Record<string, { score: number | null; coverage?: number | null; self_reported?: boolean; deductions?: { check_id: string; title: string; points: number }[] }>;

/** The Sentriq mark as a chart: four ring parts and the tail each fill with one score. */
/** With `overall`, the whole mark is one gauge: it fills clockwise and ends with the tail, 20 points a part.
 *  Without it, each part shows its own area. */
export function Watch({ scores: areas, overall, className = "", track = "var(--track)", fill = "var(--accent)" }: { scores: Scores; overall?: number | null; className?: string; track?: string; fill?: string }) {
  const gauge = overall !== undefined;
  const scores: Scores = gauge ? Object.fromEntries([...RING, "privacy"].map((k, i) => [k, { score: Math.max(0, Math.min(100, Math.round(overall ?? 0) * 5 - i * 100)) }])) : areas;
  return (
    <svg viewBox="2 2 61 61" className={className} fill="none" strokeWidth="10" role="img"
      aria-label={gauge ? (overall === null ? "No overall score" : `Overall score ${Math.round(overall!)} out of 100`) : Object.entries(AREAS).map(([k, n]) => `${n}: ${scores[k]?.score ?? "not measured"}`).join(", ")}>
      {RING.map((k, i) => {
        const a = 9 + (i + 1) * 72 + 6.5, end = a + 59 * ((scores[k]?.score ?? 0) / 100);
        return <g key={k} className={`part p-${k}`}><path stroke={track} d={`M${point(a)}A20 20 0 0 1 ${point(a + 59)}`} />{end > a && <path className="fill" pathLength={1} stroke={fill} d={`M${point(a)}A20 20 0 0 1 ${point(end)}`} />}</g>;
      })}
      <g className="tail"><g className="part p-privacy"><path stroke={track} d={`M${point(45, 12)}L${point(45, 38)}`} />
      {!!scores.privacy?.score && <path stroke={fill} d={`M${point(45, 12)}L${point(45, 12 + 26 * (scores.privacy.score / 100))}`} />}</g></g>
    </svg>
  );
}

/** Home page scene: the mark frames the lamp and its ring never stops turning, passing behind the tower.
 *  Photo and mark use the same drawing size, so they line up on every screen. */
export function Lighthouse() {
  preload("/photos/lighthouse.webp", { as: "image", fetchPriority: "high" });
  const p = (d: number, r = 20) => [r * Math.cos((d * Math.PI) / 180), r * Math.sin((d * Math.PI) / 180)].map((n) => n.toFixed(2)).join(" ");
  const same = { viewBox: "0 0 1750 1000", preserveAspectRatio: "xMidYMid slice", className: "scene", "aria-hidden": true, fill: "none" } as const;
  const place = "translate(1190 420) scale(8.8)";
  const wedge = (half: number, r: number) => `M0 0L${p(45 - half, r)}A${r} ${r} 0 0 1 ${p(45 + half, r)}Z`;
  const ring = (colour: string) => <g className="turn draw">{RING.map((k, i) => { const a = 9 + (i + 1) * 72 + 6.5; return <g key={k}><path className="fill" pathLength={1} stroke={colour} d={`M${p(a)}A20 20 0 0 1 ${p(a + 59)}`} /></g>; })}</g>;
  return (
    <>
      <svg {...same}><image href="/photos/lighthouse.webp" width="1750" height="1000" preserveAspectRatio="xMidYMid slice" /></svg>
      <div className="shade" />
      <svg {...same}>
        <defs>
          <radialGradient id="beam" gradientUnits="userSpaceOnUse" cx="0" cy="0" r="66"><stop offset="0" stopColor="#f2fffc" /><stop offset=".14" stopColor="#b9f7ec" stopOpacity=".95" /><stop offset=".4" stopColor="#6ce1cf" stopOpacity=".8" /><stop offset=".7" stopColor="#6ce1cf" stopOpacity=".34" /><stop offset="1" stopColor="#6ce1cf" stopOpacity="0" /></radialGradient>
          <radialGradient id="lamp" gradientUnits="userSpaceOnUse" cx="0" cy="0" r="13"><stop offset="0" stopColor="#fff" stopOpacity=".95" /><stop offset=".35" stopColor="#c9fbf2" stopOpacity=".5" /><stop offset="1" stopColor="#6ce1cf" stopOpacity="0" /></radialGradient>
          <filter id="soft" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="1.6" /></filter>
          <clipPath id="lit"><path d={wedge(9.5, 30)} /></clipPath>
          <mask id="front" maskUnits="userSpaceOnUse" x="0" y="0" width="1750" height="1000"><rect width="1750" height="1000" fill="#fff" />
            <path d="M1155 400H1224L1251 500 1238 530 1259 852H1130L1146 530 1132 500Z" fill="#000" stroke="#000" strokeWidth="16" strokeLinejoin="round" /></mask>
          <mask id="below" maskUnits="userSpaceOnUse" x="0" y="0" width="1750" height="1000"><rect width="1750" height="1000" fill="#fff" />
            <path d="M1134 482H1249L1251 500 1238 530 1259 852H1130L1146 530 1132 500Z" fill="#000" /></mask>
        </defs>
        {/* The tail of the Q is the light itself. Ring pieces turn aqua while they pass through it. */}
        <g mask="url(#below)"><g transform={place} className="beam"><path d={wedge(15, 66)} fill="url(#beam)" opacity=".38" filter="url(#soft)" /><path d={wedge(9.5, 66)} fill="url(#beam)" /></g></g>
        <g mask="url(#front)"><g transform={place} strokeWidth="10">{ring("#fff")}<g clipPath="url(#lit)">{ring("#6ce1cf")}</g></g></g>
        <g transform={place} className="beam"><circle r="13" fill="url(#lamp)" /></g>
      </svg>
    </>
  );
}

export function ScoreRows({ scores, bars, help }: { scores: Scores; bars?: boolean; help?: (area: string) => ReactNode }) {
  return (
    <dl className="divide-y divide-line">{Object.entries(AREAS).map(([k, n]) => {
      const s = scores[k];
      return (
        <div key={k} className="flex items-baseline justify-between gap-4 py-2.5">
          <dt className="min-w-0 flex-1"><span className="flex items-center gap-2">{help && <Icon name={k} className="size-[1.15rem] text-accent" />}{n}{help?.(k)}</span>{s?.self_reported && <span className="block text-sm text-soft">From your own answers</span>}
            {!!s?.coverage && s.coverage < 100 && <span className="block text-sm text-soft">{s.coverage}% of checks completed</span>}{bars && s?.score != null && <span className="mt-1.5 block max-w-72"><Meter value={s.score} /></span>}</dt>
          <dd className={s?.score == null ? "text-soft" : "font-head text-xl font-semibold tabular-nums"}>{s?.score == null ? "Not measured" : Math.round(s.score)}</dd>
        </div>);
    })}</dl>
  );
}

export function Evidence({ data }: { data: Record<string, unknown> }) {
  const rows = Object.entries(data).filter(([, v]) => v !== null);
  if (!rows.length) return null;
  return <div className="space-y-1 rounded-lg bg-page p-3">{rows.map(([k, v]) => <p key={k} className="code"><span className="text-soft">{k.replaceAll("_", " ")}: </span>{typeof v === "object" ? JSON.stringify(v) : String(v)}</p>)}</div>;
}

export function Copy({ text, label = "Copy" }: { text: string; label?: string }) {
  const [done, setDone] = useState(false);
  return <button type="button" className="btn2 shrink-0" onClick={async () => { await navigator.clipboard.writeText(text); setDone(true); setTimeout(() => setDone(false), 2000); }}><Icon name={done ? "check" : "copy"} className="size-4" />{done ? "Copied" : label}</button>;
}
