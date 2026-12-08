import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { stubApi } from "../../test/stubApi";
import { Instructions } from "./Instructions";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows the agent's instructions, with nothing to edit", async () => {
  stubApi({ "/api/instructions": { text: "You are the UnderCover Agent." } });
  const { container } = render(<Instructions />);
  expect(
    await screen.findByText("You are the UnderCover Agent."),
  ).toBeDefined();
  expect(screen.getByText(/Read only/)).toBeDefined();
  expect(container.querySelector("input, textarea, button, select")).toBeNull();
  expect(container.querySelector("[contenteditable]")).toBeNull();
});

it("says when the instructions cannot be read", async () => {
  stubApi({});
  render(<Instructions />);
  expect(
    await screen.findByText("No answer for /api/instructions"),
  ).toBeDefined();
});
