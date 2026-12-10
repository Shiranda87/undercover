import { type APIRequestContext, expect, test } from "@playwright/test";

// These tests stand in for the queue agent and the harness by calling the API
// through the dashboard's proxy, and watch the pages update without a reload.

async function send(
  request: APIRequestContext,
  method: "post" | "put",
  path: string,
  data: object,
) {
  const response = await request[method](path, { data });
  expect(response.ok()).toBe(true);
  return (await response.json()) as { run_id: number };
}

test("the queue page shows the run's to-do list", async ({ page, request }) => {
  await page.goto("/");
  const run = page.locator("section", {
    has: page.getByRole("heading", { name: "Current run" }),
  });
  await expect(run).toBeVisible();

  const { run_id } = await send(request, "post", "/api/runs", {
    max_claims: 2,
  });
  const todos = (first: string) => ({
    todos: [
      { content: "CLM-1005: trip delay", status: first },
      { content: "CLM-1006: baggage", status: "to_do" },
    ],
  });
  await send(
    request,
    "put",
    `/api/runs/${String(run_id)}/todos`,
    todos("to_do"),
  );
  const list = run.getByRole("list", { name: "To-do list" });
  await expect(list.getByText("CLM-1005: trip delay")).toBeVisible();
  await expect(list.getByText("To do")).toHaveCount(2);

  await send(
    request,
    "put",
    `/api/runs/${String(run_id)}/todos`,
    todos("done"),
  );
  await expect(list.getByText("Done")).toBeVisible();
  await expect(run.getByText(/1 of 2 to-dos settled/)).toBeVisible();
});

test("a claim that fails twice is left for a handler", async ({
  page,
  request,
}) => {
  await page.goto("/claims/CLM-1010");
  const heading = page.locator(".claim-heading");
  for (const reason of ["TimeoutError: timed out", "502 from the provider"]) {
    await send(request, "post", "/api/claims/CLM-1010/start", {
      thread_id: reason,
    });
    await send(request, "post", "/api/claims/CLM-1010/release", { reason });
    await expect(page.getByText(reason)).toBeVisible();
  }
  await expect(heading.getByText("Left for a handler")).toBeVisible();
  await expect(page.getByText("Failed", { exact: true })).toHaveCount(2);
});
