import type { Text } from "../api";
import { useApi } from "../hooks";

export function Instructions() {
  const { data, error } = useApi<Text>("/api/instructions");
  if (error) return <p className="notice">{error}</p>;
  if (!data) return <p className="notice">Loading the instructions</p>;
  return (
    <>
      <h1>The agent&apos;s instructions</h1>
      <p className="soft">
        Read only. The agent is given these instructions with the policy
        wording.
      </p>
      <section className="panel">
        <p className="prose reading">{data.text}</p>
      </section>
    </>
  );
}
