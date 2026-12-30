"use client";
import Link from "next/link";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { when, whenTime } from "@/lib/api";

const PATHS: Record<string, string> = {
  overview: "M4 13a8 8 0 0 1 16 0M12 13l4-4M4 13v5h16v-5",
  domains: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18ZM3 12h18M12 3c5 5 5 13 0 18M12 3c-5 5-5 13 0 18",
  assessments: "M8 4H5v17h14V4h-3M8 3h8v4H8zM8.500 14l2.500 2.500 4.500-5",
  findings: "M12 4 2.500 20h19L12 4ZM12 10v4.500M12 17.200v.1",
  privacy: "M6 11h12v9H6zM8.500 11V8a3.500 3.500 0 0 1 7 0v3",
  team: "M9 11a3.500 3.500 0 1 0 0-7 3.500 3.500 0 0 0 0 7ZM2.500 20c0-7 13-7 13 0M16 4.500a3.500 3.500 0 0 1 0 6.200M18 14.500c2.300.8 3.500 2.700 3.500 5.500",
  settings: "M4 7h9M17 7h3M4 17h3M11 17h9M15 4.500v5M9 14.500v5",
  admin: "M12 3l7.500 3v5.500c0 4.500-3 7.800-7.500 9.500-4.500-1.700-7.500-5-7.500-9.500V6L12 3ZM12 8.500v4M12 15.500v.1",
  shield: "M12 3l7.500 3v5.500c0 4.500-3 7.800-7.500 9.500-4.500-1.700-7.500-5-7.500-9.500V6L12 3ZM8.500 12l2.500 2.500 4.500-5",
  guide: "M12 6.500C10 5 7 4.500 3.500 5v13.500C7 18 10 18.500 12 20c2-1.500 5-2 8.500-1.500V5C17 4.500 14 5 12 6.500ZM12 6.500V20",
  logout: "M10 4H5v16h5M15 8l4 4-4 4M19 12H9.500", sun: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8ZM12 2.500v2M12 19.500v2M2.500 12h2M19.500 12h2M5.300 5.300l1.400 1.400M17.300 17.300l1.400 1.400M18.700 5.300l-1.400 1.400M6.700 17.300l-1.400 1.400",
  moon: "M20 14.500A8.500 8.500 0 0 1 9.500 4a8.500 8.500 0 1 0 10.500 10.500Z", device: "M3 5h18v11H3zM9 20h6M12 16v4", phone: "M7 3h10v18H7zM11 18h2",
  help: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18ZM9.500 9.500a2.500 2.500 0 1 1 3.700 2.200c-.8.4-1.200.9-1.200 1.800M12 16.500v.1", idea: "M9 18h6M10 21h4M8.500 15a6.500 6.500 0 1 1 7 0v0H8.500Z",
  close: "M6 6l12 12M18 6 6 18", user: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM4.500 20.500c0-7.500 15-7.500 15 0", bell: "M6 16V11a6 6 0 0 1 12 0v5l1.500 2h-15L6 16ZM10 21h4",
  look: "M12 3a9 9 0 1 0 0 18c1.500 0 2-1 1.500-2-.8-1.600.2-3 2-3H18c2 0 3-1.500 3-4 0-5-4-9-9-9ZM7.500 12v.1M9.500 8v.1M14.500 8v.1", monitoring: "M12 4a8.500 8.500 0 1 0 8.500 8.500M12 8v4.500l3 2M16 3.500a8 8 0 0 1 5 5", report: "M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6", building: "M5 21V4h9v17M14 9h5v12M3 21h18M8 8h3M8 12h3M8 16h3",
  activity: "M3 12h4l3-7 4 14 3-7h4", refresh: "M20 11a8 8 0 0 0-14.500-3.500L4 9M4 4.500V9h4.500M4 13a8 8 0 0 0 14.500 3.500L20 15M20 19.500V15h-4.500", download: "M12 4v11M7.500 10.500 12 15l4.500-4.500M5 20h14", plus: "M12 5v14M5 12h14",
  email: "M3.500 6h17v12h-17zM3.500 7l8.500 6.500L20.500 7", website: "M3 5h18v14H3zM3 9h18M6 7v.1M8.500 7v.1", dns: "M4 4h16v6H4zM4 14h16v6H4zM7.500 7v.1M7.500 17v.1", exposure: "M2.500 12C6 5.500 18 5.500 21.500 12 18 18.500 6 18.500 2.500 12ZM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6Z",
  certificate: "M12 3a6 6 0 1 0 0 12 6 6 0 0 0 0-12ZM8.500 14 7 21l5-2.500 5 2.500-1.500-7M9.800 9l1.600 1.600 2.900-3.100", share: "M4 12v8h16v-8M12 15V4M8 8l4-4 4 4", copy: "M9 9h11v11H9zM5 15H4V4h11v1", send: "M21 3 3 10.500l7 3 3 7L21 3ZM10 13.500 21 3", trash: "M5 7h14M9 7V4h6v3M7 7l1 13h8l1-13", search: "M10.500 4a6.500 6.500 0 1 0 0 13 6.500 6.500 0 0 0 0-13ZM15.500 15.500 21 21",
  more: "M8 9.500l4-4 4 4M8 14.500l4 4 4-4",
  check: "M5 12.500 10 17.500 19.500 7", arrow: "M5 12h14M13 6l6 6-6 6",
};
/** Without a size of its own an icon is 20px. An unsized svg would fill the page. */
export const Icon = ({ name, className = "" }: { name: string; className?: string }) => (
  <svg viewBox="0 0 24 24" aria-hidden className={`shrink-0 ${/(^|\s)size-/.test(className) ? "" : "size-5"} ${className}`} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d={PATHS[name]} /></svg>
);

export const Meter = ({ value, label }: { value: number; label?: string }) => (
  <span className="block h-1.5 overflow-hidden rounded-full bg-[var(--track)]" role={label ? "meter" : undefined} aria-label={label} aria-valuenow={label ? Math.round(value) : undefined} aria-valuemin={label ? 0 : undefined} aria-valuemax={label ? 100 : undefined}>
    <span className="block h-full rounded-full bg-accent" style={{ width: `${Math.max(0, Math.min(100, value))}%` }} /></span>
);

export function Tile({ label, value, note, href, icon, children }: { icon: string; label: string; value: ReactNode; note: ReactNode; href: string; children?: ReactNode }) {
  return (
    <Link href={href} className="card group min-w-0 flex flex-col p-4 sm:p-5 transition-colors hover:border-accent">
      <span className="flex items-center justify-between gap-2 text-soft"><span className="flex min-w-0 items-center gap-2"><Icon name={icon} className="size-[1.15rem] text-accent" />{label}</span><Icon name="arrow" className="size-4 opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100" /></span>
      <span className="mt-1 font-head text-2xl font-semibold tracking-tight sm:text-3xl">{value}</span>
      {children}<span className="mt-1.5 text-sm text-soft">{note}</span>
    </Link>
  );
}

export type Point = { id: string; at: string; score: number };
/** Overall score of each finished assessment, oldest first. One step per assessment, always on a 0 to 100 scale. */
export function History({ points }: { points: Point[] }) {
  const box = useRef<HTMLDivElement>(null), [w, setW] = useState(640), [on, setOn] = useState<number | null>(null);
  useEffect(() => {
    const o = new ResizeObserver(([e]) => setW(e.contentRect.width));
    o.observe(box.current!);
    return () => o.disconnect();
  }, []);
  const H = 210, L = 34, R = 44, T = 16, B = 30, last = points.length - 1;
  const x = (i: number) => L + (i * (w - L - R)) / Math.max(1, last), y = (v: number) => T + ((100 - v) * (H - T - B)) / 100;
  const hit = on === null ? null : points[on];
  return (
    <div ref={box} className="relative" onPointerLeave={() => setOn(null)}
      onPointerMove={(e) => { const left = e.currentTarget.getBoundingClientRect().left; setOn(Math.max(0, Math.min(last, Math.round(((e.clientX - left - L) / (w - L - R)) * last)))); }}>
      <svg width={w} height={H} aria-hidden className="block max-w-full">
        {[0, 50, 100].map((v) => <g key={v}><line x1={L} x2={w - R} y1={y(v)} y2={y(v)} stroke="var(--line)" /><text x={L - 8} y={y(v) + 4} textAnchor="end" fontSize="12" fill="var(--soft)">{v}</text></g>)}
        {on !== null && <line x1={x(on)} x2={x(on)} y1={T} y2={H - B} stroke="var(--soft)" />}
        <polyline points={points.map((p, i) => `${x(i)},${y(p.score)}`).join(" ")} fill="none" stroke="var(--accent)" strokeWidth="2" strokeLinejoin="round" />
        {points.map((p, i) => <circle key={p.id} cx={x(i)} cy={y(p.score)} r={on === i ? 6 : 4.5} fill="var(--accent)" stroke="var(--card)" strokeWidth="2" />)}
        <text x={x(last) + 11} y={y(points[last].score) + 5} fontSize="15" fontWeight="600" fill="var(--ink)">{Math.round(points[last].score)}</text>
        <text x={L} y={H - 8} fontSize="12" fill="var(--soft)">{when(points[0].at)}</text>
        {when(points[0].at) !== when(points[last].at) && <text x={w - R} y={H - 8} textAnchor="end" fontSize="12" fill="var(--soft)">{when(points[last].at)}</text>}
      </svg>
      {hit && <div className="card pointer-events-none absolute top-0 px-3 py-2 text-sm shadow-lg" style={{ left: Math.max(0, Math.min(w - 150, x(on!) - 75)), width: 150, top: y(hit.score) > 100 ? 8 : 100 }}><b className="font-head text-lg">{Math.round(hit.score)}</b><span className="block text-soft">{whenTime(hit.at)}</span></div>}
      <table className="sr-only"><caption>Overall score by assessment</caption><thead><tr><th>Date</th><th>Score</th></tr></thead><tbody>{points.map((p) => <tr key={p.id}><td>{whenTime(p.at)}</td><td>{Math.round(p.score)}</td></tr>)}</tbody></table>
    </div>
  );
}
