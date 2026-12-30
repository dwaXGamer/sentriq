import { execFileSync } from "node:child_process";
import { createHmac } from "node:crypto";
import { readdirSync, readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

const DOMAIN = process.env.E2E_DOMAIN!, OUT = process.env.E2E_SHOTS;
const PASS = "a long test password";

function link(to: string, subject: string) {
  const dir = `${process.env.SENTRIQ_STORAGE_DIR}/outbox`;
  for (const f of readdirSync(dir)) {
    const m = readFileSync(`${dir}/${f}`, "utf8").replace(/=\r?\n/g, "").replaceAll("=3D", "=");
    if (m.includes(`To: ${to}`) && m.includes(subject)) return m.match(/http:\/\/localhost:3900(\S+#token=\S+)/)![1];
  }
  throw new Error("no email");
}
function totp(secret: string, step: number) {
  const bits = [...secret].map((c) => "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567".indexOf(c).toString(2).padStart(5, "0")).join("");
  const key = Buffer.from(bits.match(/.{8}/g)!.map((b) => parseInt(b, 2))), msg = Buffer.alloc(8);
  msg.writeBigUInt64BE(BigInt(step));
  const h = createHmac("sha1", key).update(msg).digest(), o = h[19] & 15;
  return String((h.readUInt32BE(o) & 0x7fffffff) % 1e6).padStart(6, "0");
}
const shot = async (p: Page, name: string) => { if (OUT) await p.screenshot({ path: `${OUT}/${name}.png`, fullPage: true }); };
async function signUp(p: Page, name: string, email: string) {
  await p.goto("/register");
  await p.getByLabel("Your name").fill(name);
  await p.getByLabel("Work email").fill(email);
  await p.getByLabel("Password", { exact: true }).fill(PASS);
  await p.getByRole("button", { name: "Create account" }).click();
  await expect(p.getByRole("heading", { name: "Check your email" })).toBeVisible();
  await expect(async () => link(email, "Confirm")).toPass({ timeout: 5000 });
  await p.goto(link(email, "Confirm"));
  await p.getByRole("button", { name: "Confirm my email" }).click();
  await expect(p.getByRole("heading", { name: "Email confirmed" })).toBeVisible();
  expect(p.url()).not.toContain("token");
}
async function login(p: Page, email: string) {
  await p.goto("/login");
  await p.getByLabel("Email").fill(email);
  await p.getByLabel("Password", { exact: true }).fill(PASS);
  await p.getByRole("button", { name: "Log in" }).click();
}

test("a business signs up, checks its domain and works on the results", async ({ page, browser }) => {
  const problems: string[] = [];
  page.on("console", (m) => { if (m.type() === "error" && !/status of (401|403|409)/.test(m.text())) problems.push(m.text()); });
  page.on("pageerror", (e) => problems.push(String(e)));

  await page.goto("/");
  await shot(page, "01-home");
  await signUp(page, "Owner Person", "owner@example.com");
  await login(page, "owner@example.com");
  await page.getByLabel("Business name").fill("Digital Mindset");
  await page.getByRole("button", { name: "Continue" }).click();

  await page.getByLabel("Domain", { exact: true }).fill(`https://www.${DOMAIN}/contact`);
  await page.getByRole("button", { name: "Add domain" }).click();
  await expect(page.getByText(`_sentriq-verification.${DOMAIN}`)).toBeVisible();
  await page.getByRole("button", { name: "Check now" }).click();
  await expect(page.getByText("We did not find the record yet")).toBeVisible({ timeout: 15000 });
  await shot(page, "02-verify");
  execFileSync("docker", ["exec", "sentriq-pg", "psql", "-U", "sentriq", "sentriq_e2e", "-c", "update domains set status='VERIFIED', verified_at=now()"]);
  await page.reload();

  await page.getByRole("button", { name: "Run assessment" }).click();
  await expect(page.getByRole("heading", { name: `Checking ${DOMAIN}` })).toBeVisible();
  await expect(page.getByRole("region", { name: "What Sentriq did" }).getByText(/^DNS TXT/).first()).toBeVisible({ timeout: 20000 });
  if (await page.locator(".radar").count()) {
    const angle = () => page.locator(".radar").evaluate((e) => getComputedStyle(e).transform).catch(() => "gone");
    const first = await angle(); await page.waitForTimeout(150); expect(await angle()).not.toBe(first);
  }
  await shot(page, "03-live");
  await expect(page.getByRole("button", { name: "Download PDF report" })).toBeVisible({ timeout: 60000 });
  await page.getByText(/What Sentriq did, step by step/).click();
  await expect(page.getByText("Working out your score")).toBeVisible();
  await page.getByText(/What Sentriq did, step by step/).click();
  await shot(page, "03-result");
  const [pdf] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Download PDF report" }).click()]);
  const file = OUT ? `${OUT}/report.pdf` : (await pdf.path())!;
  if (OUT) await pdf.saveAs(file);
  expect(readFileSync(file).subarray(0, 5).toString()).toBe("%PDF-");

  // The site's firewall may turn the scanner away. That must give no score, never a guess.
  // The rest of the journey needs a score, so one is set in this throwaway database only.
  if (await page.getByText("so there is no overall score").isVisible()) {
    await expect(page.getByText("The website's firewall stopped our check", { exact: true })).toBeVisible();
    execFileSync("docker", ["exec", "sentriq-pg", "psql", "-U", "sentriq", "sentriq_e2e", "-c", "update risk_scores set overall=94"]);
  }
  await page.getByRole("link", { name: "Overview", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Fix these first" })).toBeVisible();
  await expect(page.getByText("This is your first score")).toBeVisible();
  for (const box of await page.locator("main svg[viewBox='0 0 24 24']").evaluateAll((e) => e.map((x) => x.getBoundingClientRect().width))) expect(box).toBeLessThan(33);
  await expect(page.getByRole("img", { name: /^Overall score \d+ out of 100$/ })).toBeVisible();
  await shot(page, "04-overview");
  // Made-up older results, only in this throwaway database, to test the score line.
  execFileSync("docker", ["exec", "sentriq-pg", "psql", "-U", "sentriq", "sentriq_e2e", "-v", "ON_ERROR_STOP=1", "-c", `
    do $$ declare a assessments; r risk_scores; n int; k uuid; begin
      select * into a from assessments limit 1; select * into r from risk_scores limit 1;
      for n in 1..4 loop k := gen_random_uuid();
        insert into assessments select (jsonb_populate_record(a, jsonb_build_object('id', k, 'created_at', a.created_at - n * interval '9 days'))).*;
        insert into risk_scores select (jsonb_populate_record(r, jsonb_build_object('id', gen_random_uuid(), 'assessment_id', k, 'overall', 94 - n * 11, 'created_at', r.created_at - n * interval '9 days'))).*;
      end loop; end $$`]);
  await page.reload();
  await expect(page.getByText(/^Up \d+ since the last assessment/)).toBeVisible();
  const line = page.locator("section", { has: page.getByRole("heading", { name: "Score over time" }) });
  await expect(line.locator("circle")).toHaveCount(5);
  await line.locator("svg").hover({ position: { x: 40, y: 90 } });
  await expect(line.locator("b")).toHaveText("50");
  await shot(page, "04b-history");

  await page.getByRole("link", { name: "Findings", exact: true }).click();
  await page.getByRole("button", { expanded: false }).filter({ hasText: "CAA" }).click();
  await page.getByLabel("Status").selectOption("IN_PROGRESS");
  await page.getByLabel("Note (optional)").fill("Asked our DNS provider");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText("Saved")).toBeVisible();
  await expect(page.getByText("In progress. Asked our DNS provider")).toBeVisible();
  await expect(page.getByText("CAA record, in plain words.")).toBeVisible();
  await page.getByRole("button", { name: "Tell me more" }).click();
  await expect(page.getByRole("dialog").getByText("Think of it like this")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  const [sheet] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Save as a spreadsheet" }).click()]);
  expect(readFileSync((await sheet.path())!, "utf8")).toContain("No CAA record");
  await shot(page, "05-finding");
  await page.getByRole("link", { name: "Guide", exact: true }).click();
  await page.getByPlaceholder("Find a word").fill("dnssec");
  await expect(page.locator("#dnssec").getByText("To fix")).toBeVisible();
  await page.getByPlaceholder("Find a word").fill("");

  // Made-up changes, only in this throwaway database, to test how they are shown.
  await page.getByRole("link", { name: "Monitoring", exact: true }).click();
  await expect(page.getByText("No changes yet")).toBeVisible();
  await expect(page.getByRole("button", { name: /Every day/ })).toBeDisabled();
  await page.getByRole("button", { name: "Every month" }).click();
  await expect(page.getByText("On watch", { exact: true })).toBeVisible();
  await expect(page.getByText("In 30 days")).toBeVisible();
  execFileSync("docker", ["exec", "sentriq-pg", "psql", "-U", "sentriq", "sentriq_e2e", "-v", "ON_ERROR_STOP=1", "-c", `
    insert into monitoring_changes (id, created_at, organisation_id, domain_id, assessment_id, kind, tone, title, detail)
    select gen_random_uuid(), now(), a.organisation_id, a.domain_id, a.id, x.* from (select * from assessments order by created_at desc limit 1) a, (values
      ('problem', 'worse', 'No HSTS header', '{"severity":"MEDIUM"}'::jsonb), ('config', 'info', 'Mail servers changed', '{"before":"mx1.example.com","after":"mx2.example.com"}'::jsonb),
      ('fixed', 'better', 'No CAA record', '{}'::jsonb), ('score', 'worse', 'Score went down from 94 to 90', '{}'::jsonb)) x`]);
  await page.getByRole("link", { name: "Overview", exact: true }).click();
  await page.getByRole("link", { name: "Monitoring 4 new changes" }).click();
  await expect(page.getByText("mx2.example.com")).toBeVisible();
  await expect(page.getByRole("link", { name: "Monitoring", exact: true })).toBeVisible(); // the count clears once you have looked
  await shot(page, "05b-monitoring");

  await page.getByRole("link", { name: "Data protection", exact: true }).click();
  await page.getByRole("button", { name: "Start" }).click();
  const yes = page.getByRole("radio", { name: "Yes", exact: true });
  await yes.nth(0).check(); await yes.nth(1).check();
  await page.getByRole("radio", { name: "No", exact: true }).nth(2).check();
  await expect(page.getByText("3 of 22")).toBeVisible();
  await expect(page.getByText("67", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByText("3 of 22")).toBeVisible();
  await shot(page, "06-privacy");

  await page.getByRole("link", { name: "Team", exact: true }).click();
  await page.getByLabel("Email").fill("viewer@example.com");
  await page.locator("select[name=role]").selectOption("VIEWER");
  await page.getByRole("button", { name: "Send invitation" }).click();
  await expect(page.getByText("Invitation sent to viewer@example.com")).toBeVisible();
  const other = await (await browser.newContext()).newPage();
  await signUp(other, "Viewer Person", "viewer@example.com");
  await other.goto(link("viewer@example.com", "Join"));
  await other.getByRole("link", { name: "Log in" }).click();
  await other.getByLabel("Email").fill("viewer@example.com");
  await other.getByLabel("Password", { exact: true }).fill(PASS);
  await other.getByRole("button", { name: "Log in" }).click();
  await other.getByRole("button", { name: "Join" }).click();
  await expect(other.getByRole("heading", { name: "Fix these first" })).toBeVisible();
  await other.getByRole("link", { name: "Domains", exact: true }).click();
  await expect(other.getByRole("heading", { name: DOMAIN })).toBeVisible();
  await expect(other.getByRole("button", { name: "Run assessment" })).toHaveCount(0);

  await page.getByRole("link", { name: "Settings", exact: true }).click();
  await page.getByRole("button", { name: "Look and feel" }).click();
  await page.getByRole("button", { name: "Violet" }).click();
  await page.getByRole("switch", { name: /Score over time/ }).uncheck();
  await expect.poll(() => page.locator("[data-accent]").evaluate((e) => getComputedStyle(e).getPropertyValue("--accent"))).toBe("#6546b8");
  await shot(page, "09-look");
  await page.getByRole("button", { name: "PDF report" }).click();
  await page.getByRole("button", { name: "Copper" }).click();
  await page.getByLabel("Prepared by (optional)").fill("Digital Mindset");
  await page.getByRole("button", { name: "Save report settings" }).click();
  await expect(page.getByText("Your next PDF will use this")).toBeVisible();
  await shot(page, "10-report");
  await page.reload();
  await expect(page.getByLabel("Prepared by (optional)")).toHaveValue("Digital Mindset");
  await expect(page.locator("[data-accent=violet]")).toBeVisible(); // choices survive a reload
  await page.getByRole("button", { name: "Security" }).click();
  await expect(page.getByText("(this device)")).toBeVisible();
  await page.getByRole("button", { name: "Turn on two-step login" }).click();
  const secret = (await page.locator("p.code").textContent())!;
  const step = Math.floor(Date.now() / 30000);
  await page.getByLabel("Code from the app").fill(totp(secret, step));
  await page.getByRole("button", { name: "Confirm" }).click();
  await page.getByRole("button", { name: "I saved them" }).click();
  await page.getByRole("button", { name: "Log out" }).click(); // always one click away
  await page.waitForURL("**/login");
  await login(page, "owner@example.com");
  await page.getByLabel("Code from your authenticator app").fill(totp(secret, step + 1));
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByRole("heading", { name: "Fix these first" })).toBeVisible();

  execFileSync("docker", ["exec", "sentriq-pg", "psql", "-U", "sentriq", "sentriq_e2e", "-c", "update users set is_platform_admin=true where email='owner@example.com'"]);
  await page.goto("/admin");
  await expect(page.getByText("Verified domains")).toBeVisible();
  await expect(page.getByLabel("Plan for Digital Mindset")).toBeVisible();
  await shot(page, "07-admin");

  await page.goto("/app");
  await page.getByRole("button", { name: /Your account/ }).click();
  await page.getByRole("button", { name: "Dark", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Fix these first" })).toBeVisible();
  await shot(page, "08-dark");
  await page.setViewportSize({ width: 375, height: 800 });
  for (const path of ["/", "/login", "/app", "/app/domains", "/app/assessments", "/app/findings", "/app/monitoring", "/app/privacy", "/app/guide", "/app/team", "/app/settings", "/app/settings?tab=look", "/app/settings?tab=security", "/app/settings?tab=report", "/admin"]) {
    await page.goto(path);
    await expect(page.locator("h1")).toBeVisible();
    const over = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    expect(over, `${path} scrolls sideways`).toBeLessThanOrEqual(0);
    if (["/", "/app", "/app/findings", "/app/monitoring"].includes(path)) await shot(page, `m${path.replaceAll("/", "-")}`);
  }
  // The real clock, queue and worker: a check falls due, the ownership record is gone from real DNS,
  // so nothing is scanned and monitoring stops itself.
  execFileSync("docker", ["exec", "sentriq-pg", "psql", "-U", "sentriq", "sentriq_e2e", "-c", "update domains set verified_at = now() - interval '60 days'", "-c", "update monitoring_configurations set next_run_at = now()"]);
  await expect(async () => {
    await page.goto("/app/monitoring");
    await expect(page.getByText("We could not confirm that this domain is still yours").first()).toBeVisible({ timeout: 1500 });
  }).toPass({ timeout: 25000 });
  const box = `${process.env.SENTRIQ_STORAGE_DIR}/outbox`;
  await expect.poll(() => readdirSync(box).some((f) => readFileSync(`${box}/${f}`, "utf8").includes("Subject: Monitoring stopped for"))).toBe(true);
  expect(problems).toEqual([]);
});
