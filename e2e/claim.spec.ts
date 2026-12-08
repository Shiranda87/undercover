import { expect, test } from "@playwright/test";

const REASONS = {
  reason: "The fracture was a sudden injury during the trip.",
  policy_section: "7. Emergency Medical",
};

test("the agent's steps appear while the page is open", async ({
  page,
  request,
}) => {
  await page.goto("/#/claims/CLM-1002");
  await expect(page.getByText("No steps yet.")).toBeVisible();
  await request.post("/api/claims/CLM-1002/start");
  await expect(page.getByText("In progress")).toBeVisible();
  const steps = page.locator(".steps li");
  await request.post("/api/claims/CLM-1002/steps", {
    data: { title: "Read claim CLM-1002", detail: "" },
  });
  await expect(steps).toHaveCount(1);
  await request.post("/api/claims/CLM-1002/steps", {
    data: { title: "Read policy POL-2002", detail: "" },
  });
  await expect(steps).toHaveCount(2);
  await expect(steps.nth(0)).toContainText("Read claim CLM-1002");
  await expect(steps.nth(1)).toContainText("Read policy POL-2002");
});

test("a handler signs off a held payout, which pays it", async ({
  page,
  request,
}) => {
  await request.post("/api/claims/CLM-1003/start");
  await request.post("/api/claims/CLM-1003/approve", {
    data: { payout: 3750, ...REASONS },
  });
  const refused = await request.post("/api/claims/CLM-1003/pay", {
    data: { amount: 3750 },
  });
  expect(refused.status()).toBe(403);

  await page.goto("/");
  const row = page.locator("tbody tr", { hasText: "CLM-1003" });
  await expect(row).toContainText("Waiting for sign-off");
  await row.getByRole("link").click();
  await expect(
    page.getByText("The payment is waiting for a handler's sign-off"),
  ).toBeVisible();
  const button = page.getByRole("button", { name: "Sign off" });
  await expect(button).toBeDisabled();
  await page.getByLabel("Signing off as").selectOption("Dana Whitfield");
  await button.click();
  await expect(page.getByText("Signed off by Dana Whitfield")).toBeVisible();
  await expect(page.getByText("Paid $3,750.00")).toBeVisible();
  await expect(button).toBeHidden();

  const claim = await request.get("/api/claims/CLM-1003");
  expect(await claim.json()).toMatchObject({
    status: "decided",
    payment: { amount: 3750 },
    sign_off: { handler_id: "HND-01" },
  });
});
