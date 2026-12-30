"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { Icon } from "@/components/dash";
import { AppProvider, useApp, type Prefs } from "@/components/explain";
import { Field, Form, Loading, Notice } from "@/components/ui";
import { api, ApiError, initials, orgId } from "@/lib/api";
import { OrgContext, type Me, type Org } from "@/lib/org";

const NAV = [["/app", "Overview"], ["/app/domains", "Domains"], ["/app/assessments", "Assessments"], ["/app/findings", "Findings"], ["/app/monitoring", "Monitoring"], ["/app/privacy", "Data protection"], ["/app/team", "Team"], ["/app/guide", "Guide"], ["/app/settings", "Settings"]];

function Theme() {
  const { prefs, setPrefs } = useApp();
  return (
    <div role="group" aria-label="Light or dark" className="grid grid-cols-3 gap-1 rounded-xl bg-black/25 p-1">{([["light", "sun", "Light"], ["dark", "moon", "Dark"], ["system", "device", "Auto"]] as const).map(([v, icon, label]) => (
      <button key={v} aria-pressed={prefs.theme === v} title={v === "system" ? "Follow this device" : undefined} onClick={() => setPrefs({ theme: v }).catch(() => {})} className={`flex min-h-10 items-center justify-center gap-1.5 rounded-lg text-sm ${prefs.theme === v ? "bg-[var(--nav)] font-medium text-[var(--bright)] ring-1 ring-white/20" : "text-[#e3eaee] hover:bg-white/10"}`}><Icon name={icon} className="size-4" />{label}</button>))}</div>
  );
}

/** One quiet row in the sidebar. Everything about you opens from it. */
function Account({ me, logout }: { me: Me; logout: () => void }) {
  const [open, setOpen] = useState(false), box = useRef<HTMLDivElement>(null), button = useRef<HTMLButtonElement>(null), path = usePathname();
  useEffect(() => setOpen(false), [path]);
  useEffect(() => {
    if (!open) return;
    const away = (e: PointerEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); button.current?.focus(); } };
    addEventListener("pointerdown", away); addEventListener("keydown", esc);
    return () => { removeEventListener("pointerdown", away); removeEventListener("keydown", esc); };
  }, [open]);
  const row = "flex min-h-12 w-full items-center gap-3.5 rounded-xl px-3 text-left hover:bg-white/15";
  return (
    <><div ref={box} className="relative mt-4 border-t border-white/15 pt-4 lg:mt-3">
      {open && <div id="account" className="mb-3 glass rounded-2xl p-3 text-white lg:absolute lg:bottom-full lg:left-0 lg:mb-1 lg:w-80 lg:shadow-2xl">
        <div className="px-3 pb-4 pt-2"><p className="font-head font-semibold">{me.name}</p><p className="break-all text-sm text-[#e3eaee]">{me.email}</p></div>
        <div className="border-y border-white/20 px-1 py-4"><p className="mb-2.5 px-2 text-sm text-[#e3eaee]">Appearance</p><Theme /></div>
        <div className="pt-2"><Link href="/app/settings" onClick={() => setOpen(false)} className={row}><Icon name="user" />Profile and settings</Link>
          {me.is_platform_admin && <Link href="/admin" className={row}><Icon name="admin" />Platform admin</Link>}</div></div>}
      <button ref={button} aria-label={`Your account, ${me.name}`} aria-expanded={open} aria-controls="account" onClick={() => setOpen(!open)} className={`flex w-full items-center gap-2.5 rounded-xl px-1 py-2 text-left ${open ? "bg-white/10" : "hover:bg-white/5"}`}><span aria-hidden className="grid size-9 shrink-0 place-items-center rounded-full bg-[var(--nav)] font-head text-sm font-semibold text-[var(--bright)]">{initials(me.name)}</span><span className="line-clamp-2 min-w-0 flex-1 break-words leading-snug text-white">{me.name}</span><Icon name="more" className="size-4 text-[#b7c6d0]" /></button>
    </div>
    <button onClick={logout} className="mt-1 flex min-h-11 w-full items-center gap-3 rounded-xl px-3 text-left text-[#d5e0e6] hover:bg-white/10 hover:text-white"><Icon name="logout" />Log out</button></>
  );
}

export default function Portal({ children }: { children: React.ReactNode }) {
  const path = usePathname(), router = useRouter();
  const [prefs, setPrefs] = useState<Prefs | null>(null), [me, setMe] = useState<Me | null>(null), [orgs, setOrgs] = useState<Org[] | null>(null), [error, setError] = useState("");
  const [current, setCurrent] = useState<string | null>(null), [open, setOpen] = useState(false);
  const refresh = useCallback(async () => {
    try {
      const [m, list, p] = await Promise.all([api<Me>("/auth/me"), api<Org[]>("/organisations"), api<Prefs>("/account/preferences")]);
      setPrefs((old) => old ?? p);
      const pick = list.find((o) => o.id === orgId.get()) ?? list[0];
      orgId.set(pick?.id ?? null);
      setMe(m); setOrgs(list); setCurrent(pick?.id ?? null);
    } catch (e) {
      if ((e as ApiError).status === 401) router.replace("/login"); else setError((e as Error).message);
    }
  }, [router]);
  const [unread, setUnread] = useState(0);
  useEffect(() => {
    if (!current) return;
    let live = true;
    const count = () => api<{ count: number }>("/monitoring/unread").then((r) => { if (live) setUnread(r.count); }).catch(() => {});
    count(); addEventListener("sentriq-seen", count);
    return () => { live = false; removeEventListener("sentriq-seen", count); };
  }, [current, path]);
  useEffect(() => { refresh(); }, [refresh]);
  useEffect(() => setOpen(false), [path]);

  if (error) return <main className="p-8"><Notice bad>{error}</Notice></main>;
  if (!me || !orgs || !prefs) return <main className="p-8"><Loading /></main>;
  const org = orgs.find((o) => o.id === current);
  const logout = async () => { await api("/auth/logout", "POST").catch(() => {}); orgId.set(null); router.replace("/login"); };

  return (
    <AppProvider initial={prefs}><div className="lg:grid lg:min-h-dvh lg:grid-cols-[15.5rem_1fr]">
      <a href="#main" className="sr-only focus:not-sr-only">Skip to content</a>
      <aside className="sticky top-0 z-40 bg-midnight/80 text-white backdrop-blur-xl backdrop-saturate-150 lg:bg-midnight lg:backdrop-filter-none lg:flex lg:h-dvh lg:flex-col lg:p-5">
        <div className="flex items-center justify-between p-4 lg:p-0"><Link href="/app"><img src="/logo-reversed.svg" alt="Sentriq overview" className="h-9" /></Link>
          <button className="min-h-11 rounded-lg border border-white/30 px-4 lg:hidden" aria-expanded={open} aria-controls="menu" onClick={() => setOpen(!open)}>{open ? "Close" : "Menu"}</button></div>
        <div id="menu" className={`${open ? "block" : "hidden"} px-4 pb-5 lg:flex lg:min-h-0 lg:flex-1 lg:flex-col lg:p-0`}>
          {orgs.length > 1 && <label className="mt-6 block"><span className="mb-1 block text-sm text-[#b7c6d0]">Organisation</span>
            <select className="min-h-11 w-full rounded-lg border border-white/30 bg-midnight px-2" value={current ?? ""} onChange={(e) => { orgId.set(e.target.value); setCurrent(e.target.value); router.push("/app"); }}>{orgs.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}</select></label>}
          {org && <nav aria-label="Main" className="mt-3 grid grid-cols-2 gap-1 lg:mt-6 lg:min-h-0 lg:flex-1 lg:auto-rows-min lg:grid-cols-1 lg:overflow-y-auto">{NAV.map(([href, label]) => {
            const on = href === "/app" ? path === href : path.startsWith(href);
            return <Link key={href} href={href} aria-current={on ? "page" : undefined} className={`flex items-center gap-3 rounded-lg px-3 py-2.5 ${on ? "bg-[var(--nav)] font-medium text-[var(--bright)]" : "text-[#d5e0e6] hover:bg-white/5"}`}><Icon name={href.split("/")[2] ?? "overview"} /><span className="flex-1">{label}</span>{href === "/app/monitoring" && unread > 0 && <span className="min-w-6 rounded-full bg-[var(--bright)] px-1.5 text-center text-sm font-semibold tabular-nums text-midnight">{unread > 99 ? "99+" : unread}<span className="sr-only"> new changes</span></span>}</Link>;
          })}</nav>}
          <Account me={me} logout={logout} />
        </div>
      </aside>
      <main id="main" className="min-w-0 px-4 py-8 sm:px-8 lg:px-12 lg:py-11"><div className="mx-auto max-w-7xl">
        {org ? <OrgContext value={{ org, me, refresh }}><div key={org.id}>{children}</div></OrgContext> :
          <div className="max-w-md"><h1 className="mb-3">Add your business</h1><p className="mb-6 text-soft">Your domains, results and team live here. Only people you invite can see them.</p>
            <Form button="Continue" onSend={async (d) => { const o = await api("/organisations", "POST", { name: d.name, industry: d.industry || null, size: d.size || null }); orgId.set(o.id); await refresh(); router.push("/app/domains"); }}>
              <Field label="Business name" name="name" required minLength={2} maxLength={160} /><Field label="Industry (optional)" name="industry" maxLength={80} />
              <label className="block"><span className="mb-1.5 block font-medium">Number of people (optional)</span><select name="size" className="field"><option value="">Choose</option>{["1-10", "11-50", "51-200", "200+"].map((s) => <option key={s}>{s}</option>)}</select></label>
            </Form></div>}
      </div></main>
    </div></AppProvider>
  );
}
