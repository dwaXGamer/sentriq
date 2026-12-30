import { expect, test } from "@playwright/test";

test("home page: frosted header, phone menu and film", async ({ page }) => {
  const problems: string[] = [];
  page.on("console", (m) => { if (m.type() === "error") problems.push(m.text()); });
  page.on("pageerror", (e) => problems.push(String(e)));
  await page.goto("/");
  await expect(page.locator("h1")).toBeVisible();
  const angle = () => page.locator(".turn").first().evaluate((e) => getComputedStyle(e).transform);
  const first = await angle();
  await page.waitForTimeout(300);
  expect(await angle()).not.toBe(first); // the ring keeps turning
  for (const name of ["lighthouse", "harare", "servers", "night-sky", "lighthouse-tall"]) {
    const r = await page.request.get(`/photos/${name}.webp`);
    expect(r.headers()["content-type"], name).toBe("image/webp");
  }
  await expect(page.getByRole("link", { name: "Brandon Mushori" })).toBeVisible(); // the licence needs this credit
  for (const name of ["Assess", "Mail", "Shield", "Privacy", "Monitor", "Intelligence"]) await expect(page.getByRole("heading", { name: `Sentriq ${name}` })).toBeVisible();
  await expect(page.getByText("This is not in Sentriq yet")).toBeVisible();
  const bar = page.locator("header.bar");
  await expect(bar).not.toHaveClass(/\bon\b/);

  await page.getByRole("link", { name: "See how it works" }).click();
  await expect(bar).toHaveClass(/\bon\b/);
  const blur = await page.locator(".bar-in").evaluate((e) => getComputedStyle(e, "::before").backdropFilter);
  expect(blur).toContain("blur(24px)");

  const film = page.locator("video");
  await film.scrollIntoViewIfNeeded();
  await expect.poll(() => film.evaluate((v: HTMLVideoElement) => v.currentTime), { timeout: 10_000 }).toBeGreaterThan(0.3);
  await film.evaluate((v: HTMLVideoElement) => v.pause());

  const question = page.locator("#faq details").first();
  await question.locator("summary").click();
  await expect(question.locator("p")).toBeVisible();

  await page.setViewportSize({ width: 375, height: 740 });
  await page.getByRole("button", { name: "Open menu" }).click();
  await expect(page.locator("#site-menu").getByRole("link", { name: "What we check" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator("#site-menu").getByRole("link", { name: "What we check" })).toBeHidden();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  expect(problems).toEqual([]);
});

test("film waits for the visitor when they prefer less motion", async ({ browser }) => {
  const page = await browser.newPage({ reducedMotion: "reduce" });
  await page.goto("/#how");
  const film = page.locator("video");
  await film.scrollIntoViewIfNeeded();
  await page.waitForTimeout(1200);
  expect(await film.evaluate((v: HTMLVideoElement) => v.paused)).toBe(true);
  await page.close();
});

test("login offers Google and explains when its keys are missing", async ({ page }) => {
  await page.goto("/register");
  await expect(page.getByRole("link", { name: "Continue with Google" })).toBeVisible();
  await page.goto("/login");
  await page.getByRole("link", { name: "Continue with Google" }).click();
  await expect(page.getByText("Login with Google is not switched on yet")).toBeVisible();
  expect(page.url()).not.toContain("#");
  await page.getByLabel("Password", { exact: true }).fill("shown");
  await page.getByRole("button", { name: "Show password" }).click();
  await expect(page.getByLabel("Password", { exact: true })).toHaveAttribute("type", "text");
});
