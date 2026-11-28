import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

const PASSWORD = "e2e-password-1";

async function newUser(request: APIRequestContext, onboarded = true) {
  const email = `e2e-${Date.now()}-${Math.floor(Math.random() * 1e6)}@test.dev`;
  const r = await request.post("/api/auth/register", { data: { email, password: PASSWORD, persona: "ai_ml" } });
  expect(r.ok()).toBeTruthy();
  const { token } = await r.json();
  if (onboarded) {
    await request.put("/api/settings", { headers: { Authorization: `Bearer ${token}` },
      data: { persona: "ai_ml", onboarded: true, saved_searches: ["rag"], scout_limit: 2, scouting_enabled: false } });
  }
  return { email, token };
}

async function signIn(page: Page, email: string) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL(/\/(inbox|onboarding)/);   // session stored before we navigate elsewhere
}

/** Analyse a known-good GigSim job and wait until it is waiting for approval. */
async function draftReady(request: APIRequestContext, token: string, jobId: string) {
  const h = { Authorization: `Bearer ${token}` };
  await request.post(`/api/jobs/${jobId}/analyze`, { headers: h });
  await expect.poll(async () => (await (await request.get(`/api/jobs/${jobId}`, { headers: h })).json()).status, { timeout: 150_000, intervals: [2000] })
    .toBe("awaiting_approval");
}

test("onboarding: new user picks persona, budget and searches", async ({ page, request }) => {
  const { email } = await newUser(request, false);
  await signIn(page, email);
  await expect(page).toHaveURL(/onboarding/);
  await page.getByTestId("persona").selectOption("data_analyst");
  await page.getByTestId("connects-budget").fill("60");
  await page.getByTestId("saved-searches").fill("dashboard, dbt");
  await page.getByTestId("finish-onboarding").click();
  await expect(page).toHaveURL(/inbox/);
  await expect(page.getByRole("heading", { name: "Job inbox" })).toBeVisible();
  const s = await (await request.get("/api/settings", { headers: { Authorization: `Bearer ${(await page.evaluate(() => JSON.parse(localStorage.getItem("gigbid.session")!).token))}` } })).json();
  expect(s.persona).toBe("data_analyst");
  expect(s.weekly_connects_budget).toBe(60);
});

test("approving a proposal submits it once and shows evidence on hover", async ({ page, request }) => {
  const { email, token } = await newUser(request);
  await draftReady(request, token, "job-0001");
  await signIn(page, email);
  await page.goto("/studio/job-0001");
  const claim = page.getByTestId("claim").filter({ hasText: "62%" }).first();
  await claim.hover();
  await expect(page.getByRole("tooltip")).toContainText("ai_ml-case-rag-helpdesk");
  await expect(page.getByTestId("dry-run")).toContainText("Connects");
  await page.getByTestId("approve").click();
  await expect(page.getByTestId("submitted")).toBeVisible({ timeout: 60_000 });
  const pipe = await (await request.get("/api/proposals/pipeline", { headers: { Authorization: `Bearer ${token}` } })).json();
  expect(pipe.board.submitted.filter((c: any) => c.job_id === "job-0001").length).toBe(1);
});

test("rejecting requires and records a reason", async ({ page, request }) => {
  const { email, token } = await newUser(request);
  await draftReady(request, token, "job-0002");
  await signIn(page, email);
  await page.goto("/studio/job-0002");
  await page.getByTestId("reject-open").click();
  await expect(page.getByTestId("reject-confirm")).toBeDisabled();
  await page.getByTestId("reject-reason").fill("budget too low for scope");
  await page.getByTestId("reject-confirm").click();
  await expect.poll(async () => (await (await request.get("/api/jobs/job-0002", { headers: { Authorization: `Bearer ${token}` } })).json()).values.status,
    { timeout: 60_000 }).toBe("rejected");
  const a = await (await request.get("/api/analytics", { headers: { Authorization: `Bearer ${token}` } })).json();
  expect(JSON.stringify(a.top_rejection_reasons)).toContain("budget too low");
});

test("editing a draft re-runs compliance and asks for approval again", async ({ page, request }) => {
  const { email, token } = await newUser(request);
  await draftReady(request, token, "job-0001");
  await signIn(page, email);
  await page.goto("/studio/job-0001");
  const editor = page.getByTestId("draft-editor");
  await editor.fill((await editor.inputValue()) + " Message me on WhatsApp +1 555 222 3333.");
  await page.getByTestId("save-edit").click();
  await expect(page.getByTestId("approve")).toBeVisible({ timeout: 60_000 });
  await expect(page.getByTestId("draft-editor")).not.toHaveValue(/WhatsApp/);
});

test("degraded mode banner when the marketplace is unavailable @mobile", async ({ page, request }) => {
  const { email } = await newUser(request);
  await page.route("**/api/health", (r) => r.fulfill({ json: { status: "ok", marketplace: "unavailable", error: "GigSim unreachable: ConnectError" } }));
  await signIn(page, email);
  await expect(page.getByTestId("degraded-banner")).toBeVisible();
  await expect(page.getByTestId("degraded-banner")).toContainText("queued");
});
