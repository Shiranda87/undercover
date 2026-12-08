import { expect, test } from "@playwright/test";

test("the agent's instructions are shown, read only", async ({
  page,
  request,
}) => {
  const response = await request.get("/api/instructions");
  const { text } = (await response.json()) as { text: string };
  await page.goto("/");
  await page.getByRole("link", { name: "Instructions" }).click();
  await expect(
    page.getByRole("heading", { name: "The agent's instructions" }),
  ).toBeVisible();
  await expect(page.locator(".prose")).toHaveText(text);
  await expect(page.locator("input, textarea, select, button")).toHaveCount(0);
});
