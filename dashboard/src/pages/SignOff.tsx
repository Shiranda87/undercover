import { useState } from "react";
import { post, type Handler } from "../api";
import { useApi } from "../hooks";

/** The control a handler uses to sign off a payout over the limit. */
export function SignOff({
  claimId,
  onSigned,
}: Readonly<{ claimId: string; onSigned: () => void }>) {
  const { data: handlers = [] } = useApi<Handler[]>("/api/handlers");
  const [handlerId, setHandlerId] = useState("");
  const [sending, setSending] = useState(false);
  const [problem, setProblem] = useState("");

  function signOff() {
    setSending(true);
    post(`/api/claims/${claimId}/sign-off`, { handler_id: handlerId }).then(
      onSigned,
      (error: unknown) => {
        setProblem(String(error).replace(/^Error: /, ""));
        setSending(false);
      },
    );
  }

  return (
    <div className="inset sign-off">
      <p>
        This payout is over the limit, so it is paid when a handler signs it
        off.
      </p>
      <label>
        Signing off as
        <select
          value={handlerId}
          onChange={(event) => {
            setHandlerId(event.target.value);
          }}
        >
          <option value="">Choose your name</option>
          {handlers
            .filter((handler) => handler.can_approve_over_limit)
            .map((handler) => (
              <option key={handler.handler_id} value={handler.handler_id}>
                {handler.name}
              </option>
            ))}
        </select>
      </label>
      <button type="button" disabled={!handlerId || sending} onClick={signOff}>
        Sign off
      </button>
      {problem && <p role="alert">{problem}</p>}
    </div>
  );
}
