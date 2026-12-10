import { api, type Run } from "../api";
import { time } from "../format";
import { REFRESH_MS, useLoad } from "../useLoad";
import { TodoChip } from "./Chips";
import { Message } from "./Message";

export function RunPanel() {
  const { data: run, error } = useLoad(api.getCurrentRun, REFRESH_MS);

  return (
    <section className="panel stacked" aria-labelledby="run-title">
      <h2 id="run-title">Current run</h2>
      {run === undefined && <Message error={error} />}
      {run === null && (
        <p className="muted">
          No run yet. The agent's to-do list appears here when a run starts.
        </p>
      )}
      {run && <RunDetails run={run} />}
    </section>
  );
}

function RunDetails({ run }: Readonly<{ run: Run }>) {
  const settled = run.todos.filter(
    (todo) => todo.status === "done" || todo.status === "left_for_handler",
  ).length;
  const state = run.finished_at
    ? `finished at ${time(run.finished_at)}`
    : "running";
  return (
    <>
      <p className="run-meta muted">
        Started at {time(run.started_at)}, capped at {run.max_claims} claims,{" "}
        {state}. {settled} of {run.todos.length} to-dos settled.
      </p>
      {run.todos.length === 0 ? (
        <p className="muted">The agent hasn't written its to-do list yet.</p>
      ) : (
        <ol className="todos" aria-label="To-do list">
          {run.todos.map((todo, index) => (
            <li className="todo" key={`${String(index)}-${todo.content}`}>
              <TodoChip status={todo.status} />
              <span>{todo.content}</span>
            </li>
          ))}
        </ol>
      )}
      {run.summary && <p className="run-summary">{run.summary}</p>}
    </>
  );
}
