// Capture real screens of a running GigBid for docs/images (demo GIF frames + report screenshots).
// Usage: node scripts/capture.mjs <email> <password> <approvalJobId> <outDir>
import { chromium } from "@playwright/test";

const [email, password, jobId, out] = process.argv.slice(2);
const base = process.env.E2E_BASE_URL ?? "http://127.0.0.1:8000";
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
const shot = async (name) => { await page.waitForTimeout(1200); await page.screenshot({ path: `${out}/${name}.png` }); console.log("shot", name); };

await page.goto(base + "/login");
await shot("00_login");
await page.getByLabel("Email").fill(email);
await page.getByLabel("Password").fill(password);
await page.getByRole("button", { name: "Sign in" }).click();
await page.waitForURL(/inbox/);
await shot("01_inbox");
await page.goto(base + `/jobs/${jobId}`);
await shot("02_job_detail");
await page.goto(base + `/studio/${jobId}`);
await page.getByTestId("claim").first().waitFor();
const claim = page.getByTestId("claim").filter({ hasText: /\d/ }).first();
await claim.hover();
await shot("03_studio_evidence_hover");
await page.getByTestId("dry-run").scrollIntoViewIfNeeded();
await shot("04_studio_dry_run");
await page.getByTestId("approve").click();
await page.getByTestId("run-timeline").waitFor();
await shot("05_streaming_run");
await page.getByTestId("submitted").waitFor({ timeout: 90_000 });
await shot("06_submitted");
await page.goto(base + "/messages");
await page.getByRole("button", { name: "Check for client replies" }).click();
await page.waitForTimeout(8000);
await page.reload();
await shot("08_messages");
for (const [p, n] of [["/pipeline", "07_pipeline"], ["/runs", "09_runs"], ["/analytics", "10_analytics"], ["/settings", "11_settings"]]) {
  await page.goto(base + p);
  await shot(n);
}
const phone = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true });
await phone.goto(base + "/login");
await phone.evaluate(() => 0);
await phone.getByLabel("Email").fill(email);
await phone.getByLabel("Password").fill(password);
await phone.getByRole("button", { name: "Sign in" }).click();
await phone.waitForURL(/inbox/);
await phone.waitForTimeout(1200);
await phone.screenshot({ path: `${out}/12_mobile_inbox.png` });
await browser.close();
