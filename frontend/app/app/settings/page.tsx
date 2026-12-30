"use client";
import QRCode from "qrcode";
import { useEffect, useState, type ReactNode } from "react";
import { Icon } from "@/components/dash";
import { useApp, What, type Prefs } from "@/components/explain";
import { Copy, Field, Form, Loading, Notice, Title } from "@/components/ui";
import { api, initials, useApi, when, whenTime } from "@/lib/api";
import { can, useOrg } from "@/lib/org";

const Card = ({ title, note, children }: { title: ReactNode; note?: ReactNode; children: ReactNode }) => <section className="card p-5 sm:p-7"><h2>{title}</h2>{note && <p className="mt-1.5 max-w-[62ch] text-soft">{note}</p>}<div className="mt-5">{children}</div></section>;

function Switch({ on, onChange, title, note }: { on: boolean; onChange: (v: boolean) => void; title: string; note: string }) {
  return <label className="flex cursor-pointer items-center justify-between gap-6 py-4"><span><span className="block font-medium">{title}</span><span className="block text-soft">{note}</span></span><input type="checkbox" role="switch" className="switch" checked={on} onChange={(e) => onChange(e.target.checked)} /></label>;
}

function Choice({ label, value, options, onPick }: { label: string; value: string; options: { v: string; t: string; icon?: string; colour?: string }[]; onPick: (v: string) => void }) {
  return <div role="group" aria-label={label} className="grid grid-cols-2 gap-2.5 sm:flex sm:flex-wrap">{options.map((o) => (
    <button key={o.v} type="button" aria-pressed={value === o.v} onClick={() => onPick(o.v)} className={`flex min-h-12 items-center gap-2.5 rounded-xl border-2 px-4 text-left ${value === o.v ? "border-accent font-medium" : "border-line hover:border-[#8396a4]"}`}>
      {o.colour && <span className="size-5 rounded-full" style={{ background: o.colour }} />}{o.icon && <Icon name={o.icon} />}{o.t}{value === o.v && <Icon name="check" className="ml-auto size-4 text-accent" />}</button>))}</div>;
}

/** Saves a choice as soon as it is made and says so if that failed. */
function usePick() {
  const { prefs, setPrefs } = useApp(), [error, setError] = useState("");
  const pick = (p: Partial<Prefs>) => { setError(""); setPrefs(p).catch((e) => setError(`Not saved. ${e.message}`)); };
  return { prefs, pick, note: error ? <Notice bad>{error}</Notice> : null };
}

function Profile() {
  const { me, org, refresh } = useOrg(), [saved, setSaved] = useState(false);
  return <Card title="Your profile"><div className="mb-6 flex items-center gap-4"><span aria-hidden className="grid size-16 place-items-center rounded-full bg-[var(--nav)] font-head text-xl font-semibold text-[var(--bright)]">{initials(me.name)}</span><div className="min-w-0"><p className="break-all font-medium">{me.email}</p><p className="text-soft">{org.role[0] + org.role.slice(1).toLowerCase()} of {org.name}. Joined {when(me.created_at)}.</p></div></div>
    <Form button="Save name" className="max-w-lg space-y-4" onSend={async (d) => { setSaved(false); await api("/account", "PATCH", d); await refresh(); setSaved(true); }}><Field label="Your name" name="name" defaultValue={me.name} required maxLength={120} autoComplete="name" />{saved && <Notice>Saved.</Notice>}</Form></Card>;
}

function Look() {
  const { prefs, pick, note } = usePick();
  const show = (k: string, on: boolean) => pick({ hidden: on ? prefs.hidden.filter((x) => x !== k) : [...prefs.hidden, k] });
  return <>{note}
    <Card title="Theme"><Choice label="Theme" value={prefs.theme} onPick={(v) => pick({ theme: v as Prefs["theme"] })} options={[{ v: "light", t: "Light", icon: "sun" }, { v: "dark", t: "Dark", icon: "moon" }, { v: "system", t: "Same as device", icon: "device" }]} /></Card>
    <Card title="Colour" note="Changes buttons, charts and the menu. Only you see it."><Choice label="Colour" value={prefs.accent} onPick={(accent) => pick({ accent })} options={[{ v: "teal", t: "Teal", colour: "#0b7a6e" }, { v: "blue", t: "Blue", colour: "#1d5fae" }, { v: "violet", t: "Violet", colour: "#6546b8" }, { v: "copper", t: "Copper", colour: "#9a4a14" }, { v: "rose", t: "Rose", colour: "#a8325f" }]} /></Card>
    <Card title="Reading"><p className="mb-2.5 font-medium">Text size</p><Choice label="Text size" value={prefs.text} onPick={(text) => pick({ text })} options={[{ v: "normal", t: "Normal" }, { v: "large", t: "Large" }, { v: "larger", t: "Larger" }]} />
      <div className="mt-4 divide-y divide-line"><Switch title="Explain technical words" note="Shows a plain meaning beside words like DKIM and DNSSEC." on={prefs.explain} onChange={(explain) => pick({ explain })} /><Switch title="Less movement" note="Turns off animations." on={prefs.motion === "less"} onChange={(v) => pick({ motion: v ? "less" : "full" })} /></div></Card>
    <Card title="Overview page"><div className="-mt-4 divide-y divide-line"><Switch title="Quick numbers" note="Open problems, checks passed, certificate and data protection." on={!prefs.hidden.includes("glance")} onChange={(v) => show("glance", v)} /><Switch title="Finish setting up" note="The list of things left to do." on={!prefs.hidden.includes("setup")} onChange={(v) => show("setup", v)} /><Switch title="Score over time" note="The chart of your past scores." on={!prefs.hidden.includes("history")} onChange={(v) => show("history", v)} /></div>
      <label className="mt-4 block max-w-xs"><span className="mb-1.5 block font-medium">Page to open after login</span><select className="field" value={prefs.start} onChange={(e) => pick({ start: e.target.value })}>{[["overview", "Overview"], ["findings", "Findings"], ["domains", "Domains"], ["assessments", "Assessments"], ["privacy", "Data protection"]].map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select></label></Card></>;
}

function Alerts() {
  const { me } = useOrg(), { prefs, pick, note } = usePick();
  return <>{note}<Card title="Emails" note={`Sent to ${me.email}. Each person in your team chooses their own.`}><div className="divide-y divide-line"><Switch title="Serious problems" note="When a check finds a new critical or high problem, or an old one comes back." on={prefs.email_serious} onChange={(v) => pick({ email_serious: v })} /><Switch title="Changes found by monitoring" note="When an automatic check finds something different, or monitoring has to stop." on={prefs.email_changes} onChange={(v) => pick({ email_changes: v })} /><Switch title="Every finished assessment" note="The score and how many new problems were found." on={prefs.email_done} onChange={(v) => pick({ email_done: v })} /></div></Card></>;
}

function device(ua: string | null) {
  const s = ua ?? "", sys = [["Android", "Android"], ["iPhone", "iPhone"], ["iPad", "iPad"], ["Windows", "Windows"], ["Mac OS", "Mac"], ["Linux", "Linux"]].find(([k]) => s.includes(k))?.[1], app = [["Edg/", "Edge"], ["OPR/", "Opera"], ["Firefox/", "Firefox"], ["Chrome/", "Chrome"], ["Safari/", "Safari"]].find(([k]) => s.includes(k))?.[1];
  return { name: [app, sys].filter(Boolean).join(" on ") || "Unknown device", icon: /Android|iPhone/.test(s) ? "phone" : "device" };
}

function Sessions() {
  const { data, error, reload } = useApi<any[]>("/account/sessions"), [msg, setMsg] = useState("");
  const end = async (path: string) => { setMsg(""); try { await api(path, "DELETE"); await reload(); } catch (e) { setMsg((e as Error).message); } };
  return <Card title="Where you are logged in" note="Do not know one of these? Log it out and change your password.">{error && <Notice bad>{error.message}</Notice>}{msg && <Notice bad>{msg}</Notice>}{!data ? <Loading /> : <><ul className="divide-y divide-line">{data.map((s) => { const d = device(s.user_agent); return <li key={s.id} className="flex flex-wrap items-center gap-4 py-3.5"><Icon name={d.icon} className="size-6 text-accent" /><span className="min-w-0 flex-1"><span className="block font-medium">{d.name}{s.current && " (this device)"}</span><span className="block text-sm text-soft">Logged in {whenTime(s.created_at)}{s.ip && `, address ${s.ip}`}</span></span>{!s.current && <button className="btn2" onClick={() => end(`/account/sessions/${s.id}`)}>Log out</button>}</li>; })}</ul>{data.length > 1 && <button className="btn2 mt-4" onClick={() => end("/account/sessions")}><Icon name="logout" className="size-4" />Log out all other devices</button>}</>}</Card>;
}

function Password() {
  const [done, setDone] = useState(false);
  const { me } = useOrg(), [sent, setSent] = useState(false);
  if (!me.has_password) return <Card title="Password" note="You log in with Google, so you do not need one. You can add a password as a second way in.">{sent ? <Notice>We sent a link to {me.email}. It works for 1 hour.</Notice> : <Form button="Email me a link to add one" onSend={async () => { await api("/auth/forgot-password", "POST", { email: me.email }); setSent(true); }}>{null}</Form>}</Card>;
  if (done) return <Card title="Password"><Notice>Password changed. Your other devices were logged out.</Notice></Card>;
  return <Card title="Password" note="At least 12 characters. Three or four random words work well."><Form button="Change password" className="max-w-lg space-y-4" onSend={async (d) => { if (d.new !== d.again) throw new Error("The two new passwords are not the same"); await api("/account/password", "POST", { current: d.current, new: d.new }); setDone(true); }}><Field label="Current password" name="current" type="password" autoComplete="current-password" required /><Field label="New password" name="new" type="password" autoComplete="new-password" required minLength={12} maxLength={128} /><Field label="New password again" name="again" type="password" autoComplete="new-password" required /></Form></Card>;
}

function TwoStep() {
  const { me, refresh } = useOrg(), [setup, setSetup] = useState<{ secret: string; qr: string } | null>(null), [codes, setCodes] = useState<string[] | null>(null);
  if (codes) return <div className="space-y-4"><Notice>Two-step login is on. Save these recovery codes now. You will not see them again, and each works once.</Notice><p className="code columns-2 rounded-lg bg-page p-4">{codes.map((c) => <span key={c} className="block">{c}</span>)}</p><div className="flex gap-3"><Copy text={codes.join("\n")} /><button className="btn" onClick={async () => { await refresh(); setCodes(null); setSetup(null); }}>I saved them</button></div></div>;
  if (me.mfa_enabled) return <><p className="mb-4">On. We ask for a code each time you log in.</p><details><summary className="w-fit font-medium">Turn it off</summary><Form button="Turn off" className="mt-4 max-w-md space-y-4" onSend={async (d) => { await api("/auth/mfa/disable", "POST", d); await refresh(); }}>{me.has_password && <Field label="Password" name="password" type="password" autoComplete="current-password" required />}<Field label="Code" name="code" autoComplete="one-time-code" required minLength={6} /></Form></details></>;
  if (!setup) return <Form button="Turn on two-step login" onSend={async () => { const r = await api("/auth/mfa/setup", "POST"); setSetup({ secret: r.secret, qr: await QRCode.toDataURL(r.uri, { width: 220, margin: 2 }) }); }}><p className="max-w-[62ch]">Your password alone will not be enough to get in. You need an authenticator app such as Google Authenticator.</p></Form>;
  return <div className="grid gap-6 sm:grid-cols-[220px_1fr]"><img src={setup.qr} width={220} height={220} alt="QR code for your authenticator app" className="rounded-lg" /><div><p>Scan this with your app, or type in this key:</p><p className="code my-3">{setup.secret}</p><Form button="Confirm" onSend={async (d) => setCodes((await api("/auth/mfa/enable", "POST", d)).recovery_codes)}><Field label="Code from the app" name="code" inputMode="numeric" autoComplete="one-time-code" required minLength={6} maxLength={6} /></Form></div></div>;
}

function Business() {
  const { org, refresh } = useOrg(), [saved, setSaved] = useState(false);
  return <Card title="Business details"><Form button="Save" className="grid gap-4 sm:grid-cols-2 [&>button]:w-fit [&>button]:sm:col-span-2 [&>p]:sm:col-span-2" onSend={async (d) => { setSaved(false); await api("/organisation", "PATCH", { name: d.name, industry: d.industry || null, business_email: d.business_email || null, phone: d.phone || null, size: d.size || null }); await refresh(); setSaved(true); }}><Field label="Name" name="name" defaultValue={org.name} required minLength={2} /><Field label="Industry" name="industry" defaultValue={org.industry ?? ""} /><Field label="Business email" name="business_email" type="email" defaultValue={org.business_email ?? ""} /><Field label="Phone" name="phone" type="tel" defaultValue={org.phone ?? ""} />
    <label className="block"><span className="mb-1.5 block font-medium">Number of people</span><select name="size" className="field" defaultValue={org.size ?? ""}><option value="">Not set</option>{["1-10", "11-50", "51-200", "200+"].map((x) => <option key={x}>{x}</option>)}</select></label>{saved && <Notice>Saved.</Notice>}</Form></Card>;
}

const COVER: Record<string, string> = { midnight: "#101d2b", teal: "#173d48", blue: "#173f70", violet: "#3f2c78", copper: "#6b3210", rose: "#701f40" };
function Report() {
  const { org, refresh } = useOrg(), [r, setR] = useState(org.report), [msg, setMsg] = useState<{ t: string; bad?: boolean } | null>(null), [busy, setBusy] = useState(false);
  const put = (p: object) => { setMsg(null); setR((x: any) => ({ ...x, ...p })); };
  const save = async () => { setBusy(true); try { await api("/organisation/report", "PUT", r); await refresh(); setMsg({ t: "Saved. Your next PDF will use this." }); } catch (e) { setMsg({ t: (e as Error).message, bad: true }); } finally { setBusy(false); } };
  return <Card title="PDF report" note="Make the report yours before you send it to a client or your board. This applies to the whole business."><div className="grid items-start gap-8 xl:grid-cols-[1fr_16rem]"><div className="space-y-6">
    <div><p className="mb-2.5 font-medium">Cover colour</p><Choice label="Cover colour" value={r.colour} onPick={(colour) => put({ colour })} options={Object.entries(COVER).map(([v, colour]) => ({ v, t: v[0].toUpperCase() + v.slice(1), colour }))} /></div>
    <Field label="Prepared by (optional)" value={r.prepared_by} onChange={(e) => put({ prepared_by: e.target.value })} maxLength={120} placeholder="Your name or company" />
    <label className="block"><span className="mb-1.5 block font-medium">Opening message (optional)</span><textarea rows={4} maxLength={600} className="field" value={r.intro} onChange={(e) => put({ intro: e.target.value })} /></label>
    <div className="divide-y divide-line"><Switch title="Explain technical words" note="Adds the plain meaning to each problem." on={r.explain} onChange={(explain) => put({ explain })} /><Switch title="Show technical evidence" note="The records and values we read. Useful for IT people." on={r.evidence} onChange={(evidence) => put({ evidence })} /><Switch title="List the checks you passed" note="Shows what is already in order." on={r.passed} onChange={(passed) => put({ passed })} /></div>
    {msg && <Notice bad={msg.bad}>{msg.t}</Notice>}<button className="btn" disabled={busy} onClick={save}>{busy ? "Saving" : "Save report settings"}</button></div>
    <div aria-hidden className="mx-auto hidden aspect-[210/297] w-64 overflow-hidden rounded-lg bg-white p-4 text-[#101d2b] shadow-xl ring-1 ring-black/10 xl:block"><div className="rounded p-3.5 text-white" style={{ background: COVER[r.colour] }}><img src="/logo-reversed.svg" alt="" className="h-4" /><p className="mt-4 font-head text-sm font-semibold">Security assessment</p><p className="text-[.6rem] leading-snug">{org.name}{r.prepared_by && <><br />Prepared by {r.prepared_by}</>}</p><span className="mt-3 block h-6 w-10 rounded bg-white/30" /></div>
      {r.intro && <p className="mt-3 line-clamp-4 whitespace-pre-line text-[.6rem] leading-snug">{r.intro}</p>}<p className="mt-3 font-head text-[.7rem] font-semibold">Scores by area</p>{["Email", "Website", "DNS and domain"].map((x) => <p key={x} className="flex justify-between border-b border-[#d0dae1] py-1 text-[.6rem]"><span>{x}</span><span className="h-2 w-5 self-center rounded bg-[#d0dae1]" /></p>)}</div></div></Card>;
}

function Activity() {
  const { data, error } = useApi<any[]>("/audit-log");
  return <Card title="Recent activity" note="Who did what in your organisation.">{error ? <Notice bad>{error.message}</Notice> : !data ? <Loading /> : <ul className="divide-y divide-line">{data.slice(0, 50).map((a) => <li key={a.id} className="py-2.5"><span className="text-soft">{whenTime(a.created_at)}, {a.user ?? "Sentriq"}: </span>{(a.action[0].toUpperCase() + a.action.slice(1)).replace(/[._]/g, " ")} {a.target && <span className="break-all">({a.target})</span>}</li>)}</ul>}</Card>;
}

const TABS: [string, string, string, boolean?][] = [["profile", "Profile", "user"], ["look", "Look and feel", "look"], ["alerts", "Notifications", "bell"], ["security", "Security", "shield"], ["business", "Business", "building", true], ["report", "PDF report", "report", true], ["activity", "Activity", "activity", true]];
export default function Settings() {
  const { org } = useOrg(), tabs = TABS.filter(([, , , own]) => !own || can(org, "own")), [tab, setTab] = useState("profile");
  useEffect(() => { const read = () => { const t = new URLSearchParams(location.search).get("tab"); setTab(tabs.some(([k]) => k === t) ? t! : "profile"); }; read(); addEventListener("popstate", read); return () => removeEventListener("popstate", read); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const go = (k: string) => { setTab(k); history.pushState(null, "", `?tab=${k}`); };
  return (
    <><Title>Settings</Title><div className="grid items-start gap-6 lg:grid-cols-[13rem_1fr] lg:gap-10">
      <nav aria-label="Settings" className="grid grid-cols-2 gap-1.5 sm:grid-cols-3 lg:sticky lg:top-8 lg:grid-cols-1">{tabs.map(([k, t, icon]) => <button key={k} aria-current={tab === k ? "page" : undefined} onClick={() => go(k)} className={`flex min-h-11 items-center gap-3 rounded-lg px-3 text-left ${tab === k ? "bg-card font-medium text-accent ring-1 ring-line" : "text-soft hover:text-ink"}`}><Icon name={icon} />{t}</button>)}</nav>
      <div className="min-w-0 space-y-6">
        {tab === "profile" && <Profile />}{tab === "look" && <Look />}{tab === "alerts" && <Alerts />}
        {tab === "security" && <><Card title={<>Two-step login<What id="mfa" /></>}><TwoStep /></Card><Password /><Sessions /></>}
        {tab === "business" && <Business />}{tab === "report" && <Report />}{tab === "activity" && <Activity />}</div></div></>
  );
}
