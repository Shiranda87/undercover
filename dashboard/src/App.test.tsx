import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { claim, claimRoutes, row } from "../test/records";
import { stubApi } from "../test/stubApi";
import { App } from "./App";

const ROUTES = {
  ...claimRoutes(claim),
  "/api/claims": [row({})],
  "/api/instructions": { text: "You are the UnderCover Agent." },
};

function go(hash: string) {
  act(() => {
    window.location.hash = hash;
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

it("opens on the queue", async () => {
  stubApi(ROUTES);
  render(<App />);
  expect(await screen.findByText("Claims queue")).toBeDefined();
  expect(screen.getByText("UnderCover")).toBeDefined();
  expect(screen.getByText("Travel insurance claims")).toBeDefined();
  const queue = screen.getByRole("link", { name: "Queue" });
  expect(queue.getAttribute("aria-current")).toBe("page");
});

it("shows a claim at its own address", async () => {
  stubApi(ROUTES);
  window.location.hash = "#/claims/CLM-1001";
  render(<App />);
  expect(
    await screen.findByText("My flight home from Rome was canceled."),
  ).toBeDefined();
  expect(screen.getByText("Back to the queue").getAttribute("href")).toBe("#/");
});

it("moves between the pages as the address changes", async () => {
  stubApi(ROUTES);
  render(<App />);
  await screen.findByText("Claims queue");
  go("#/instructions");
  expect(
    await screen.findByText("You are the UnderCover Agent."),
  ).toBeDefined();
  const instructions = screen.getByRole("link", { name: "Instructions" });
  expect(instructions.getAttribute("aria-current")).toBe("page");
  expect(
    screen.getByRole("link", { name: "Queue" }).getAttribute("aria-current"),
  ).toBeNull();
  go("#/");
  expect(await screen.findByText("Claims queue")).toBeDefined();
});
