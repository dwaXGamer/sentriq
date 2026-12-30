"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Icon } from "@/components/dash";
import { What } from "@/components/explain";
import { Copy, Field, Form, Loading, Notice, Title } from "@/components/ui";
import { api, STATUS, useApi, when } from "@/lib/api";
import { can, useOrg } from "@/lib/org";

function DomainCard({ id, reload }: { id: string; reload: () => void }) {
  const { org } = useOrg(), router = useRouter();
  const { data: d, error, setData } = useApi(`/domains/${id}`);
  const [busy, setBusy] = useState(false), [msg, setMsg] = useState(""), [sure, setSure] = useState(false), [saved, setSaved] = useState(false);
  if (error) return <Notice bad>{error.message}</Notice>;
  if (!d) return <div className="card p-6"><Loading /></div>;
  const act = async (f: () => Promise<unknown>) => { setBusy(true); setMsg(""); try { await f(); } catch (e) { setMsg((e as Error).message); } finally { setBusy(false); } };
  const v = d.verification;
  return (
    <article className="card p-5 sm:p-7">
      <div className="flex flex-wrap items-center justify-between gap-4"><div><h2 className="break-all">{d.name}</h2><p className="mt-1.5 flex items-center gap-2 text-soft">{d.status === "VERIFIED" && <Icon name="check" className="size-4 text-accent" />}<span>{STATUS[d.status]}{d.verified_at && d.status === "VERIFIED" && ` ${when(d.verified_at)}`}</span></p></div>
        <div className="flex flex-wrap items-center gap-5">{d.score !== null && <Link href="/app" className="hover:text-accent"><span className="font-head text-3xl font-semibold tabular-nums">{Math.round(d.score)}</span> <span className="text-sm text-soft">latest score</span></Link>}{d.status === "VERIFIED" && can(org, "assess") && <button className="btn" disabled={busy} onClick={() => act(async () => { const a = await api("/assessments", "POST", { domain_id: id }); router.push(`/app/assessments/${a.id}`); })}><Icon name="refresh" className="size-4" />{busy ? "Starting" : "Run assessment"}</button>}</div></div>
      {msg && <div className="mt-4"><Notice bad>{msg}</Notice></div>}
      {d.status !== "VERIFIED" && (v ? (
        <div className="mt-6 border-t border-line pt-6"><h3>Prove this domain is yours<What id="dns" /></h3><p className="mt-2 max-w-[62ch] text-soft">Log in where you manage your domain's DNS, for example your hosting company or Cloudflare. Add this record, then press Check now.</p>
          <dl className="mt-4 space-y-3">{[["Type", "TXT"], ["Name", v.record_name], ["Value", v.record_value]].map(([k, val]) => <div key={k}><dt className="font-medium">{k}</dt><dd className="mt-1 flex items-center gap-3"><span className="code min-w-0 flex-1 rounded-lg bg-page p-3">{val}</span>{k !== "Type" && <Copy text={val} />}</dd></div>)}</dl>
          <p className="mt-3 text-sm text-soft">Some providers add your domain to the name for you. If so, enter only _sentriq-verification{d.name.split(".").length > 3 ? " and your subdomain" : ""}. The code works until {when(v.expires_at)}.</p>
          {v.detail && <div className="mt-4"><Notice>{v.detail}</Notice></div>}
          <button className="btn mt-5" disabled={busy} onClick={() => act(async () => { setData(await api(`/domains/${id}/verify`, "POST")); reload(); })}>{busy ? "Checking DNS" : "Check now"}</button></div>
      ) : can(org, "own") ? <button className="btn mt-5" disabled={busy} onClick={() => act(async () => setData(await api(`/domains/${id}/verify`, "POST")))}>Get a new code</button> : <p className="mt-4">The organisation's owner needs to verify this domain.</p>)}
      {(can(org, "assess") || can(org, "own")) && <details className="mt-6 border-t border-line pt-4"><summary className="w-fit font-medium">More options</summary><div className="mt-4 space-y-6"><p className="max-w-[62ch] text-soft">DKIM is a signature on your emails. Each key has a short name, called a selector.<What id="dkim" /></p>
        {can(org, "assess") && <Form button="Save selectors" className="max-w-lg space-y-3" onSend={async (f) => { await api(`/domains/${id}`, "PATCH", { dkim_selectors: f.s.split(",").map((x) => x.trim()).filter(Boolean) }); setSaved(true); }}><Field label="DKIM selectors" name="s" defaultValue={d.dkim_selectors.join(", ")} hint="Only needed if we could not find your DKIM key. Your email provider can tell you the name. Separate several with commas." />{saved && <Notice>Saved. They will be used in the next assessment.</Notice>}</Form>}
        {can(org, "own") && (sure ? <div><p className="mb-3">Remove {d.name}? You will need to verify it again to bring it back.</p><div className="flex flex-wrap gap-3"><button className="btn2" disabled={busy} onClick={() => act(async () => { await api(`/domains/${id}`, "DELETE"); reload(); })}>Yes, remove it</button><button className="btn2" onClick={() => setSure(false)}>Keep it</button></div></div> : <button className="btn2" onClick={() => setSure(true)}><Icon name="trash" className="size-4" />Remove domain</button>)}</div></details>}
    </article>
  );
}

export default function Domains() {
  const { org, me } = useOrg(), { data, error, reload } = useApi<any[]>("/domains");
  if (error) return <Notice bad>{error.message}</Notice>;
  if (!data) return <Loading />;
  return (
    <><Title note={`Your plan includes ${org.limits.domains} ${org.limits.domains === 1 ? "domain" : "domains"} and ${org.limits.assessments_per_month} assessments a month.`}>Domains</Title>
      <div className="space-y-6">{data.map((d) => <DomainCard key={d.id} id={d.id} reload={reload} />)}
        {can(org, "own") && data.length < org.limits.domains && <section className="card p-5 sm:p-7"><h2 className="mb-4">Add a domain</h2><Form button="Add domain" className="max-w-lg space-y-4" onSend={async (f) => { await api("/domains", "POST", f); await reload(); }}><Field label="Domain" name="name" placeholder="yourbusiness.co.zw" autoCapitalize="none" spellCheck={false} required hint="Only add domains your organisation owns. We ask for proof before we check anything." /></Form></section>}
        {can(org, "own") && data.length >= org.limits.domains && <section className="card flex gap-4 p-5 sm:p-7"><Icon name="website" className="mt-1 size-6 text-accent" /><div><h2>Want to check another site?</h2><p className="mt-2 max-w-[62ch] text-soft">You can check any site you own, once you prove it is yours. Your plan has room for {org.limits.domains}, and {org.limits.domains === 1 ? "it is" : "they are"} in use.{me.is_platform_admin ? " As a platform admin, you can give this business a bigger plan." : " Remove one to make space, or ask us for a bigger plan."}</p>{me.is_platform_admin && <Link href="/admin" className="btn2 mt-4"><Icon name="admin" className="size-4" />Change the plan</Link>}</div></section>}
        {!data.length && !can(org, "own") && <Notice>Ask your organisation's owner to add a domain.</Notice>}</div></>
  );
}
