import { expect, test } from "@playwright/test";

const REASONS = {
  reason: "The delay was shorter than the waiting period.",
  policy_section: "3. Trip Delay",
};

test("the queue lists the 25 claims", async ({ page }) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Claims queue" }),
  ).toBeVisible();
  await expect(page.locator("tbody tr")).toHaveCount(25);
  await expect(page.getByRole("link", { name: "CLM-1025" })).toBeVisible();
});

test("a claim opens in full, and back returns to the queue", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("link", { name: "CLM-1001" }).click();
  await expect(page).toHaveURL(/#\/claims\/CLM-1001$/);
  await expect(page.getByText("My flight home from Rome")).toBeVisible();
  await expect(page.getByText("Airport hotel, one night")).toBeVisible();
  await expect(
    page.getByText("Meridian Air cancellation notice"),
  ).toBeVisible();
  await expect(page.getByText("UnderCover Premium")).toBeVisible();
  await expect(page.getByText("Maya Patel, a customer since")).toBeVisible();
  await page.goBack();
  await expect(
    page.getByRole("heading", { name: "Claims queue" }),
  ).toBeVisible();
});

test("a decision shows on the queue without a reload", async ({
  page,
  request,
}) => {
  await page.goto("/");
  const row = page.locator("tbody tr", { hasText: "CLM-1013" });
  await expect(row).toContainText("Waiting");
  await request.post("/api/claims/CLM-1013/start");
  await expect(row).toContainText("In progress");
  await request.post("/api/claims/CLM-1013/decline", { data: REASONS });
  await expect(row).toContainText("Decided");
  await expect(row).toContainText("Declined");
});
