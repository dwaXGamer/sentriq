"use client";
import Link from "next/link";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Icon } from "@/components/dash";
import { api, useApi } from "@/lib/api";

export type Term = { id: string; name: string; full: string | null; group: string; what: string; like: string; why: string; who: string | null; checks: string[] };
export type Prefs = { theme: "light" | "dark" | "system"; accent: string; text: string; motion: string; start: string; explain: boolean; hidden: string[]; email_done: boolean; email_serious: boolean; email_changes: boolean };
type Ctx = { terms: Term[]; termFor: (checkOrId: string) => Term | undefined; explain: (id: string) => void; prefs: Prefs; setPrefs: (p: Partial<Prefs>) => Promise<void> };
const Context = createContext<Ctx | null>(null);
export const useApp = () => useContext(Context)!;

const media = "(prefers-color-scheme: dark)";
function applyTheme(theme: string) {
  const dark = theme === "dark" || (theme === "system" && matchMedia(media).matches);
  if (dark) document.documentElement.dataset.theme = "dark"; else delete document.documentElement.dataset.theme;
}

export function AppProvider({ initial, children }: { initial: Prefs; children: ReactNode }) {
  const [prefs, set] = useState(initial), [open, setOpen] = useState<Term | null>(null);
  const latest = useRef(initial), queue = useRef<Promise<unknown>>(Promise.resolve()), dialog = useRef<HTMLDialogElement>(null);
  const { data } = useApi<Term[]>("/guide"), terms = useMemo(() => data ?? [], [data]);

  useEffect(() => {
    const root = document.documentElement;
    applyTheme(prefs.theme);
    localStorage.setItem("sentriq-theme", prefs.theme);
    root.dataset.text = prefs.text; root.dataset.motion = prefs.motion;
    const m = matchMedia(media), f = () => applyTheme(prefs.theme);
    m.addEventListener("change", f);
    return () => { m.removeEventListener("change", f); delete root.dataset.text; delete root.dataset.motion; };
  }, [prefs.theme, prefs.text, prefs.motion]);

  // Shown at once, saved one after another. If saving fails, the old choice comes back.
  const setPrefs = useCallback(async (p: Partial<Prefs>) => {
    const before = latest.current;
    latest.current = { ...before, ...p }; set(latest.current);
    const mine = latest.current, save = queue.current.catch(() => {}).then(() => api("/account/preferences", "PUT", mine));
    queue.current = save;
    try { await save; } catch (e) { if (latest.current === mine) { latest.current = before; set(before); } throw e; }
  }, []);

  const termFor = useCallback((k: string) => {
    const hit = terms.find((t) => t.id === k);
    if (hit) return hit;
    return terms.flatMap((t) => t.checks.filter((c) => k === c || k.startsWith(`${c}.`)).map((c) => [c.length, t] as const)).sort((a, b) => b[0] - a[0])[0]?.[1];
  }, [terms]);
  const explain = useCallback((id: string) => { const t = termFor(id); if (t) setOpen(t); }, [termFor]);
  useEffect(() => { if (open && !dialog.current?.open) dialog.current?.showModal(); }, [open]);

  return (
    <Context value={{ terms, termFor, explain, prefs, setPrefs }}>
      <div data-accent={prefs.accent}>{children}
        <dialog ref={dialog} className="sheet" aria-labelledby="explain-title" onClose={() => setOpen(null)} onClick={(e) => { if (e.target === e.currentTarget) e.currentTarget.close(); }}>
          {open && <div className="p-6 sm:p-8"><div className="flex items-start justify-between gap-4"><div><h2 id="explain-title" className="text-2xl">{open.name}</h2>{open.full && <p className="mt-1 text-soft">Short for {open.full}</p>}</div>
            <button className="btn2 !min-h-11 !px-3" aria-label="Close" onClick={() => dialog.current?.close()}><Icon name="close" /></button></div>
            <TermBody t={open} /><Link href={`/app/guide#${open.id}`} onClick={() => dialog.current?.close()} className="link mt-6 inline-flex items-center gap-2"><Icon name="guide" className="size-4" />See every word explained</Link></div>}
        </dialog></div>
    </Context>
  );
}

export function TermBody({ t, short }: { t: Term; short?: boolean }) {
  return (
    <div className="mt-5 space-y-5">
      {!short && <p className="text-lg">{t.what}</p>}
      <div className="flex gap-3.5 rounded-xl bg-page p-4"><Icon name="idea" className="mt-0.5 size-5 text-accent" /><div><p className="font-medium">Think of it like this</p><p className="text-soft">{t.like}</p></div></div>
      <div className="flex gap-3.5"><Icon name="shield" className="mt-0.5 size-5 text-accent" /><div><p className="font-medium">Why it matters</p><p className="text-soft">{t.why}</p></div></div>
      {t.who && <div className="flex gap-3.5"><Icon name="user" className="mt-0.5 size-5 text-accent" /><div><p className="font-medium">Who can change it</p><p className="text-soft">{t.who}.</p></div></div>}
    </div>
  );
}

/** A small question mark that explains the word beside it. */
export function What({ id }: { id: string }) {
  const { termFor, explain } = useApp(), t = termFor(id);
  if (!t) return null;
  return <button type="button" aria-label={`What does ${t.name} mean?`} title={`What does ${t.name} mean?`} onClick={() => explain(id)} className="-my-2 inline-grid size-9 shrink-0 place-items-center rounded-full align-middle text-soft hover:bg-page hover:text-accent"><Icon name="help" className="size-[1.15rem]" /></button>;
}

/** The plain meaning, shown in place. People who know the words can turn it off in Settings. */
export function Plain({ id }: { id: string }) {
  const { termFor, prefs, explain } = useApp(), t = termFor(id);
  if (!t || !prefs.explain) return null;
  return <div className="flex gap-3.5 rounded-xl bg-page p-4"><Icon name="idea" className="mt-0.5 size-5 text-accent" /><div><p><b>{t.name}, in plain words.</b> {t.what}</p><p className="mt-1 text-soft">{t.like} <button type="button" className="link" onClick={() => explain(t.id)}>Tell me more</button></p></div></div>;
}
