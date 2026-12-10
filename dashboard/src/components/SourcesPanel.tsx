import type { Step } from "../api";

export function SourcesPanel({ steps }: Readonly<{ steps?: Step[] }>) {
  const sources = (steps ?? []).filter((step) => step.kind === "source");
  return (
    <section className="panel" aria-labelledby="sources-title">
      <h2 id="sources-title">What the agent read</h2>
      {sources.length === 0 ? (
        <p className="muted">
          No sections yet. The parts of the claims manual and the policy wording
          the agent reads appear here.
        </p>
      ) : (
        <ul className="sources">
          {sources.map((step) => (
            <li key={step.step_id}>{step.content}</li>
          ))}
        </ul>
      )}
    </section>
  );
}
