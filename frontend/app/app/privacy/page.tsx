"use client";
import { useRef, useState } from "react";
import { Icon, Meter } from "@/components/dash";
import { Loading, Notice, Title } from "@/components/ui";
import { api, useApi, when } from "@/lib/api";
import { can, useOrg } from "@/lib/org";

const OPTIONS = [["IMPLEMENTED", "Yes"], ["PARTIALLY_IMPLEMENTED", "Partly"], ["NOT_IMPLEMENTED", "No"], ["REQUIRES_REVIEW", "Not sure"], ["NOT_APPLICABLE", "Does not apply"]];
export default function Privacy() {
  const { org } = useOrg(), { data, error, setData } = useApi<any[]>("/compliance/assessments"), [msg, setMsg] = useState("");
  const areas = useApi<any[]>(data && !data.length ? "/compliance/frameworks" : null);
  const queue = useRef(Promise.resolve()); // saves run one after another, so answers never overwrite each other
  if (error) return <Notice bad>{error.message}</Notice>;
  if (!data) return <Loading />;
  const edit = can(org, "assess"), c = data[0];
  const start = async () => { setMsg(""); try { const n = await api("/compliance/assessments", "POST", {}); setData((d) => [n, ...(d ?? [])]); } catch (e) { setMsg((e as Error).message); } };
  const intro = "A readiness check based on your own answers. It is not legal advice or official certification.";
  if (!c) return <><Title note={intro}>Data protection</Title><section className="card p-5 sm:p-8"><h2>Find the gaps before someone else does</h2><p className="mb-6 mt-3 max-w-[62ch]">Answer 22 plain questions, informed by Zimbabwe's Cyber and Data Protection Act. You can stop and continue at any time.</p>{msg && <Notice bad>{msg}</Notice>}{edit ? <button className="btn" onClick={start}>Start</button> : <Notice>An owner or administrator can start this.</Notice>}</section>{!!areas.data?.[0]?.controls && <section className="mt-10"><h2 className="mb-4">What we ask about</h2><ul className="grid gap-x-8 sm:grid-cols-2 lg:grid-cols-3">{[...new Set(areas.data[0].controls.map((x: any) => x.category as string))].map((x) => <li key={x as string} className="flex items-center gap-3 border-b border-line py-3"><Icon name="check" className="size-4 text-accent" />{x as string}</li>)}</ul></section>}</>;
  const answer = (id: string, status: string) => {
    setMsg("");
    setData((d) => d!.map((x) => (x.id === c.id ? { ...x, responses: { ...x.responses, [id]: { ...x.responses[id], status } } } : x)));
    queue.current = queue.current.then(async () => {
      try { const n = await api(`/compliance/assessments/${c.id}/responses`, "POST", { responses: [{ control_id: id, status, note: c.responses[id]?.note ?? null }] }); setData((d) => d!.map((x) => (x.id === c.id ? { ...x, score: n.score, completed_at: n.completed_at } : x))); }
      catch (e) { setMsg(`An answer was not saved. ${(e as Error).message}`); }
    });
  };
  const controls: any[] = c.framework.controls, groups = [...new Set(controls.map((x) => x.category as string))], done = controls.filter((x) => c.responses[x.id]).length;
  return (
    <><Title note={intro}>Data protection</Title>
      <section className="card mb-8 grid gap-6 p-5 sm:grid-cols-[auto_1fr] sm:gap-12 sm:p-7"><div><p className="font-head text-5xl font-semibold tabular-nums">{c.score.score === null ? "-" : Math.round(c.score.score)}</p><p className="text-soft">Readiness score, from your answers</p></div><div><p><b>{done} of {controls.length}</b> answered</p><div className="my-2.5 max-w-md"><Meter value={(100 * done) / controls.length} label="Questions answered" /></div><p className="text-soft">Started {when(c.created_at)}</p>{c.completed_at && edit && <button className="btn2 mt-3" onClick={start}>Start a new review</button>}</div></section>
      <Notice>This question set is a draft and still needs review by a data protection professional.</Notice>{msg && <div className="mt-4"><Notice bad>{msg}</Notice></div>}
      <div className="mt-8 space-y-10">{groups.map((g) => <section key={g}><div className="mb-4 flex items-baseline justify-between gap-4"><h2>{g}</h2><span className="shrink-0 text-sm text-soft">{controls.filter((x) => x.category === g && c.responses[x.id]).length}/{controls.filter((x) => x.category === g).length} done</span></div><div className="card divide-y divide-line">{controls.filter((x) => x.category === g).map((q) => { const s = c.responses[q.id]?.status; return (
        <fieldset key={q.id} disabled={!edit} className="p-5"><legend className="float-left w-full font-medium">{q.question}</legend><p className="clear-both pt-1 text-soft">{q.why}</p><div className="mt-3 grid grid-cols-2 gap-2 sm:flex sm:flex-wrap">{OPTIONS.map(([v, l]) => <label key={v} className={`flex min-h-11 cursor-pointer items-center gap-2 rounded-lg border px-3 ${s === v ? "border-accent font-medium" : "border-line"}`}><input type="radio" name={q.id} checked={s === v} onChange={() => answer(q.id, v)} className="accent-[var(--accent)]" />{l}</label>)}</div>{s && !["IMPLEMENTED", "NOT_APPLICABLE"].includes(s) && <p className="mt-3"><b>Next step:</b> {q.action}</p>}</fieldset>); })}</div></section>)}</div></>
  );
}
