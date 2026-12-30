import Link from "next/link";
import { Areas, Film, Header } from "@/components/site";
import { Icon } from "@/components/dash";
import { Lighthouse, ScoreRows, Severity, Watch } from "@/components/ui";

// Real result from Digital Mindset's own domain. Update it from a real assessment, never by hand.
const REAL = { email: { score: 95 }, website: { score: 95 }, dns: { score: 90 }, exposure: { score: null }, privacy: { score: null } };
const CHECKS: [string, string, string, string[]][] = [
  ["email", "Email", "Can someone send fake invoices in your name?", ["SPF", "DKIM", "DMARC"]],
  ["website", "Website", "Is the connection secure, and are browser protections on?", ["HTTPS", "Certificate", "TLS", "Security headers"]],
  ["dns", "DNS and domain", "Are your domain records correct, backed up and protected from tampering?", ["Mail servers", "DNSSEC", "CAA", "Nameservers"]],
  ["exposure", "Exposure", "Can anyone open files that should be private?", ["Settings files", "Code folders", "Backups", "Folder lists", "Admin pages"]],
  ["privacy", "Data protection", "How well do you look after personal data?", ["22 plain questions", "Your own answers"]],
];
// Built modules first. Only move one out of PLANNED when it really works.
const MODULES = [
  ["email", "Sentriq Mail", "Checks if others can send email in your name, and if your domain records are in order."],
  ["shield", "Sentriq Shield", "Looks at your website from the outside: its certificate, protections and anything left open."],
  ["privacy", "Sentriq Privacy", "Asks 22 plain questions about how you handle personal data, then shows the gaps."],
  ["monitoring", "Sentriq Monitor", "Repeats your checks on a schedule, shows what changed and emails you about it."],
];
const PLANNED = [
  ["search", "Sentriq Intelligence", "Will watch for newly found weaknesses in the software your site uses, and for lookalike domains."],
];

const WHY = [
  ["Nobody is looking", "Many small businesses run a website, email and online services with no security person. A weak setting can sit there for years."],
  ["The tools speak to engineers", "Many checkers hand you codes and warnings. An owner needs to know what it means and what to do on Monday morning."],
  ["The law now expects more", "Zimbabwe's Cyber and Data Protection Act puts duties on organisations that handle personal information. It can be hard to tell where you stand."],
];
const WHO = [
  ["Business owners", "See where you stand in one number, and hand the fixes to someone who can do them."],
  ["The person who does IT", "Get the exact record or header to change, with the evidence behind it."],
  ["Whoever looks after customer data", "Work through 22 questions, see the gaps and keep a record of your progress."],
];
const FAQ = [
  ["Do I need to be technical?", "No. Results are written in plain words. The only technical step is adding one DNS record to prove the domain is yours. Your hosting company can do it for you if you send them the record."],
  ["Will the check slow down or break my website?", "It should not. We make a small, limited number of ordinary requests, like a visitor would. We never guess passwords, exploit a weakness or change a file."],
  ["Will the DNS record affect my email or website?", "No. It is a text record that only holds a code for us to read. It does not change where your email or visitors go."],
  ["Can I check a competitor or another company?", "No. Sentriq only checks a domain after its owner has added the DNS record."],
  ["How long does a check take?", "Usually less than a minute. You can close the page and come back to the result."],
  ["What does the score mean?", "Each area starts at 100 and loses points for each problem, with serious problems costing more. The overall score is a weighted average of the areas we could measure. You can open any result and see where every point went."],
  ["Why would an area say Not measured?", "Sometimes a firewall stops us, or you have not answered the data protection questions yet. We say so and leave it out of your score. We do not guess."],
  ["Does a high score mean I am safe?", "No score can promise that. It means the things we checked, from the outside, looked good on that day. Backups, staff habits and strong passwords still matter."],
  ["Does this make me compliant with the law?", "No. The data protection check shows how ready you are, based on your own answers. It is not legal advice or an official certificate."],
  ["Who can see my results?", "Only the people you invite to your organisation. You choose whether each person can look, fix or manage."],
  ["Does Sentriq watch my domain all the time?", "Not every minute, but it can repeat your checks for you. Turn on monitoring and Sentriq looks again every month, or every week or day on bigger plans. It emails you when something changes."],
  ["What does it cost?", "You can create an account and check one domain for free. Paid plans for more domains and bigger teams will come later."],
];
const Tag = ({ children }: { children: React.ReactNode }) => <p className="mb-1 text-sm font-semibold text-accent">{children}</p>;

export default function Home() {
  return (
    <>
      <Header />
      <section className="relative isolate overflow-hidden bg-midnight text-white">
        <Lighthouse />
        <div className="relative mx-auto flex max-w-6xl flex-col justify-center px-5 pb-[440px] pt-32 md:min-h-[min(100svh,860px)] md:pb-24 md:pt-36">
          <h1 className="rise max-w-[13ch] text-[2.5rem] sm:text-5xl lg:text-6xl">Know where your business is exposed.</h1>
          <p className="mt-6 max-w-[40ch] text-lg text-[#dbe6ec]">Sentriq checks your email, website and domain the way an outsider sees them, then tells you what to fix in plain words.</p>
          <div className="mt-8 flex flex-wrap gap-3"><Link href="/register" className="pill !min-h-[50px] bg-aqua !px-6 text-midnight hover:brightness-95">Check my business</Link><a href="#how" className="pill !min-h-[50px] border border-white/40 !px-6 hover:border-white">See how it works</a></div>
        </div>
      </section>
      <main className="mx-auto max-w-6xl px-5">
        <section id="how" className="pt-20">
          <h2 className="text-3xl sm:text-4xl">See how it works</h2>
          <p id="film-text" className="mb-8 mt-4 max-w-[62ch] text-soft">Add your domain, prove it is yours with one DNS record, and watch the check run live. You get a score, the reasons for it, and clear steps to fix each problem. No sound needed.</p>
          <Film />
        </section>
        <section id="checks" className="py-20"><Areas rows={CHECKS} /></section>
        <section id="modules" className="pb-20"><h2 className="text-3xl sm:text-4xl">The modules inside Sentriq</h2><p className="mt-4 max-w-[62ch] text-soft">Each module does one job. They share one login, one score and one report.</p>
          <div className="mt-9 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <article className="grid items-center gap-8 rounded-2xl bg-midnight p-7 text-white sm:grid-cols-[1fr_auto] sm:col-span-2 sm:p-9 lg:col-span-4"><div><h3 className="text-2xl sm:text-3xl">Sentriq Assess</h3><p className="mt-3 max-w-[56ch] text-lg text-[#c9d6de]">The heart of the product. It runs every check while you watch, turns the results into one score, explains each problem in plain words and writes your PDF report.</p>
              <ul className="mt-6 grid gap-x-8 gap-y-2.5 sm:grid-cols-2">{["Live checks, step by step", "One score, with reasons", "Fixes you can give to someone", "PDF reports in your style"].map((x) => <li key={x} className="flex items-center gap-3"><Icon name="check" className="text-aqua" />{x}</li>)}</ul></div>
              <Watch scores={{}} overall={100} track="#28465a" fill="#6ce1cf" className="hidden w-52 sm:block" /></article>
            {MODULES.map(([icon, t, d]) => <article key={t} className="card p-7"><Icon name={icon} className="size-8 text-accent" /><h3 className="mt-5 text-xl">{t}</h3><p className="mt-2 text-soft">{d}</p></article>)}
          </div>
          <h3 className="mt-10 text-xl">Planned next</h3><p className="mt-1 text-soft">This is not in Sentriq yet.</p>
          <div className="mt-5 grid gap-4">{PLANNED.map(([icon, t, d]) => <article key={t} className="flex gap-5 rounded-2xl border-2 border-dashed border-line p-6"><Icon name={icon} className="mt-1 size-6 text-soft" /><div><h4 className="font-head font-semibold">{t}</h4><p className="mt-1 text-soft">{d}</p></div></article>)}</div></section>
        <section className="grid items-center gap-10 pb-20 md:grid-cols-2 md:gap-16">
          <div><h2 className="text-3xl sm:text-4xl">Answers, not jargon</h2><p className="mt-4 max-w-[48ch] text-soft">Every problem says what is wrong, why it matters and what to do about it. Give it to a colleague, set a date, then check again. Sentriq marks it as fixed only when the check passes.</p><p className="mt-4 max-w-[48ch] text-soft">You can also download the whole result as a PDF for your team, your board or a client.</p></div>
          <article className="card p-6 shadow-[0_24px_60px_-30px_rgb(16_29_43/.35)] sm:p-8" aria-label="A real finding from our own domain">
            <div className="flex items-center justify-between gap-4"><h3 className="text-xl">No CAA record</h3><Severity value="LOW" /></div>
            <div className="mt-5 space-y-4"><div><Tag>What it means</Tag><p>Any certificate company may issue a certificate for your domain.</p></div><div><Tag>How to fix it</Tag><p>Add a CAA record naming the company you use, for example letsencrypt.org.</p></div></div>
            <p className="mt-6 border-t border-line pt-4 text-sm text-soft">A real finding from our own domain, digitalmindset.co.zw.</p>
          </article>
        </section>
        <section id="result" className="card grid gap-10 p-6 sm:p-10 md:grid-cols-2">
          <div><h2 className="text-3xl sm:text-4xl">We checked ourselves first</h2><p className="mt-4 max-w-[48ch] text-soft">This is the real result for digitalmindset.co.zw, the company behind Sentriq, on 30 December 2026. It scored 94. Sentriq found four small things to improve, including a missing CAA record and DNSSEC.</p><p className="mt-4 max-w-[48ch] text-soft">Our firewall stopped most exposure checks, and we had not answered the data protection questions, so those two show no score. We never fill gaps with guesses.</p></div>
          <ScoreRows scores={REAL} />
        </section>
      </main>
      <section id="why" className="mt-20 bg-midnight text-white">
        <figure className="relative h-96 sm:h-[clamp(30rem,43vw,54rem)]"><img src="/photos/harare.webp" width={2000} height={1140} loading="lazy" alt="The Harare skyline under tall white clouds" className="h-full w-full object-cover object-[8%_35%] sm:object-[50%_35%]" /><div className="absolute inset-0 bg-gradient-to-t from-midnight via-midnight/10 to-transparent" />
          <figcaption className="absolute right-4 top-4 rounded-full bg-midnight/75 px-3 py-1 text-xs text-white">Harare. Photo: <a className="underline" href="https://commons.wikimedia.org/wiki/File:Harare_movers_and_shakers.jpg">Brandon Mushori</a>, <a className="underline" href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>, cropped</figcaption></figure>
        <div className="mx-auto grid max-w-6xl gap-12 px-5 pb-20 pt-10 md:grid-cols-[2fr_3fr] md:gap-16">
        <div><h2 className="text-3xl sm:text-4xl">Why we built Sentriq</h2><p className="mt-5 max-w-[44ch] text-lg text-[#c9d6de]">Good security advice should not be only for companies that can afford a security team.</p><p className="mt-4 max-w-[44ch] text-[#c9d6de]">We are Digital Mindset, and we build websites and software for businesses in Zimbabwe. We made Sentriq so any of them can see what an outsider sees, and know what to do next.</p></div>
        <div className="divide-y divide-white/15">{WHY.map(([t, d]) => <div key={t} className="py-6 first:pt-0 last:pb-0"><h3 className="text-xl text-aqua">{t}</h3><p className="mt-2 max-w-[58ch] text-[#d5e0e6]">{d}</p></div>)}</div>
      </div></section>
      <div className="mx-auto max-w-6xl px-5">
        <section className="py-20"><h2 className="text-3xl sm:text-4xl">Who it is for</h2>
          <div className="mt-8 grid gap-8 md:grid-cols-3">{WHO.map(([t, d]) => <div key={t} className="border-t-2 border-accent pt-5"><h3 className="text-xl">{t}</h3><p className="mt-2 text-soft">{d}</p></div>)}</div></section>
        <section id="safe" className="card grid overflow-hidden md:grid-cols-2"><img src="/photos/servers.webp" width={1024} height={576} loading="lazy" alt="Rows of servers in a data centre" className="h-56 w-full object-cover md:h-full" /><div className="space-y-9 p-6 sm:p-10">
          <div><h2 className="text-2xl">Only you can check your domain</h2><p className="mt-4 max-w-[52ch] text-soft">You prove ownership by adding one DNS record. Until then, Sentriq will not touch the website. No one else can use it to look into your business.</p></div>
          <div><h2 className="text-2xl">Nothing gets broken</h2><p className="mt-4 max-w-[52ch] text-soft">We look, the way a visitor would. We never guess passwords, exploit a weakness or change a file. If we find something private in the open, we do not keep its contents.</p></div>
          </div>
        </section>
        <section id="faq" className="grid gap-8 py-20 md:grid-cols-[2fr_3fr] md:gap-16">
          <div className="md:sticky md:top-28 md:self-start"><h2 className="text-3xl sm:text-4xl">Questions people ask</h2><p className="mt-4 max-w-[38ch] text-soft">Something else on your mind? Write to <a className="link" href="mailto:info@digitalmindset.co.zw">info@digitalmindset.co.zw</a>.</p></div>
          <div className="faq divide-y divide-line border-y border-line">{FAQ.map(([q, a]) => <details key={q}><summary><h3>{q}</h3></summary><p>{a}</p></details>)}</div>
        </section>
      </div>
      <section className="relative isolate overflow-hidden bg-midnight text-white"><img src="/photos/night-sky.webp" width={1800} height={505} loading="lazy" alt="" className="absolute inset-0 -z-10 h-full w-full object-cover" /><div className="absolute inset-0 -z-10 bg-midnight/45" /><div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-8 px-5 py-20"><div><h2 className="text-3xl sm:text-4xl">See what an outsider sees</h2><p className="mt-3 max-w-[48ch] text-[#d5e0e6]">Create an account, prove the domain is yours, and get your first score.</p></div><Link href="/register" className="pill !min-h-[50px] bg-aqua !px-6 text-midnight hover:brightness-95">Check my business</Link></div></section>
      <footer className="bg-midnight text-[#c9d6de]"><div className="mx-auto max-w-6xl px-5 py-12">
        <div className="grid gap-10 sm:grid-cols-[2fr_1fr_1fr]">
          <div><img src="/logo-reversed.svg" alt="Sentriq" className="h-10" /><p className="mt-4">Always aware. Always protected.</p></div>
          <nav aria-label="Product"><p className="font-head font-semibold text-white">Product</p><ul className="mt-2">{[["#how", "How it works"], ["#checks", "What we check"], ["#why", "Why we built it"], ["#faq", "Questions"]].map(([h, t]) => <li key={h}><a className="inline-block py-1.5 hover:text-white" href={h}>{t}</a></li>)}</ul></nav>
          <div><p className="font-head font-semibold text-white">Account and contact</p><ul className="mt-2">{[["/login", "Log in"], ["/register", "Create account"], ["mailto:info@digitalmindset.co.zw", "Email us"], ["https://www.digitalmindset.co.zw", "Digital Mindset"]].map(([h, t]) => <li key={h}><a className="inline-block py-1.5 hover:text-white" href={h}>{t}</a></li>)}</ul></div>
        </div>
        <p className="mt-10 border-t border-white/15 pt-6 text-sm">Sentriq is a product of Digital Mindset. No assessment can prove that a business is completely secure.</p>
      </div></footer>
    </>
  );
}
