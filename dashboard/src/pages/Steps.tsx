import type { Step } from "../api";
import { timeOfDay } from "../format";
import { useApi } from "../hooks";
import { Panel } from "../Panel";

export function Steps({ claimId }: Readonly<{ claimId: string }>) {
  const { data: steps = [], error } = useApi<Step[]>(
    `/api/claims/${claimId}/steps`,
    1000,
  );
  return (
    <Panel title="The agent's steps">
      {steps.length === 0 && <p className="soft">{error ?? "No steps yet."}</p>}
      <ol className="steps">
        {steps.map((step) => (
          <li key={step.number}>
            <span className="step-number mono">{step.number}</span>
            <div>
              <p className="step-title">
                {step.title}
                <span className="soft mono">{timeOfDay(step.at)}</span>
              </p>
              {step.detail && <p className="soft prose">{step.detail}</p>}
            </div>
          </li>
        ))}
      </ol>
    </Panel>
  );
}
