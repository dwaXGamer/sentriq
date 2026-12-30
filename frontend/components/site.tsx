"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Icon } from "@/components/dash";
import { Watch } from "@/components/ui";

const LINKS = [["#how", "How it works"], ["#checks", "What we check"], ["#why", "Why Sentriq"], ["#faq", "FAQ"]];

export function Header() {
  const [on, setOn] = useState(false), [open, setOpen] = useState(false);
  useEffect(() => {
    const f = () => setOn(scrollY > 16);
    f(); addEventListener("scroll", f, { passive: true });
    return () => removeEventListener("scroll", f);
  }, []);
  useEffect(() => {
    if (!open) return;
    const key = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    addEventListener("keydown", key);
    return () => removeEventListener("keydown", key);
  }, [open]);
  return (
    <header className={`bar ${on || open ? "on" : ""}`}>
      <div className="bar-in">
        <Link href="/" className="shrink-0"><img src="/logo-reversed.svg" alt="Sentriq home" className="h-8 sm:h-9" /></Link>
        <nav id="site-menu" aria-label="Main" className={`ml-auto flex gap-7 text-[.95rem] ${open ? "open" : ""}`}>
          {LINKS.map(([h, t]) => <a key={h} href={h} onClick={() => setOpen(false)}>{t}</a>)}
          <Link href="/login" className="sm:!hidden">Log in</Link>
        </nav>
        <div className="flex items-center gap-2 max-[900px]:ml-auto">
          <Link href="/login" className="pill hidden border border-white/25 hover:border-white/60 sm:inline-flex">Log in</Link>
          <Link href="/register" className="pill bg-aqua text-midnight hover:brightness-95">Get started</Link>
          <button className="burger" aria-label={open ? "Close menu" : "Open menu"} aria-expanded={open} aria-controls="site-menu" onClick={() => setOpen(!open)}><i /><i /></button>
        </div>
      </div>
    </header>
  );
}

const FULL = Object.fromEntries(["email", "website", "dns", "exposure", "privacy"].map((k) => [k, { score: 100 }]));
export function Areas({ rows }: { rows: [string, string, string, string[]][] }) {
  const [on, setOn] = useState<string | undefined>();
  return (
    <div className="areas grid items-start gap-10 md:grid-cols-[2fr_3fr] md:gap-16" data-on={on}>
      <div className="md:sticky md:top-28"><h2 className="text-3xl sm:text-4xl">Five areas, one score</h2><p className="mt-4 text-soft">Each part of our logo is one area we check.</p><Watch scores={FULL} className="mt-9 hidden w-72 md:block" /></div>
      <dl className="card divide-y divide-line" onPointerLeave={() => setOn(undefined)}>{rows.map(([k, t, d, checks]) => (
        <div key={k} onPointerEnter={() => setOn(k)} className="grid grid-cols-[auto_1fr] gap-x-5 p-5 sm:p-7"><span className="row-span-2 grid size-12 place-items-center rounded-xl bg-midnight text-aqua"><Icon name={k} className="size-6" /></span>
          <dt className="font-head text-xl font-semibold">{t}</dt><dd className="mt-1">{d}<span className="mt-3.5 flex flex-wrap gap-2">{checks.map((c) => <span key={c} className="rounded-lg bg-page px-2.5 py-1 text-sm font-medium text-ink">{c}</span>)}</span></dd></div>))}</dl>
    </div>
  );
}

/** Plays silently while on screen. Visitors who prefer less motion press play themselves. */
export function Film() {
  const ref = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    const v = ref.current!;
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let byHand = false, ours = false;
    const paused = () => { if (!ours && !v.ended) byHand = true; ours = false; };
    const played = () => { byHand = false; };
    const io = new IntersectionObserver(([e]) => {
      if (e.isIntersecting && !byHand) v.play().catch(() => {});
      else if (!e.isIntersecting && !v.paused) { ours = true; v.pause(); }
    }, { threshold: 0.4 });
    v.addEventListener("pause", paused); v.addEventListener("play", played); io.observe(v);
    return () => { io.disconnect(); v.removeEventListener("pause", paused); v.removeEventListener("play", played); };
  }, []);
  return (
    <video ref={ref} muted playsInline controls preload="none" poster="/film/poster.jpg" width={1920} height={1080} className="block h-auto w-full rounded-2xl border border-line bg-midnight" aria-describedby="film-text">
      <source src="/film/how-it-works.mp4" type="video/mp4" />
    </video>
  );
}
