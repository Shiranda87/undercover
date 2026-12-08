import type { Claim as ClaimRecord } from "../api";
import { DECISION_LABELS, day, moment, money, words } from "../format";
import { useApi } from "../hooks";
import { Panel } from "../Panel";
import { StatusChip } from "../StatusChip";
import { SignOff } from "./SignOff";
import { Steps } from "./Steps";
import {
  CustomerPanel,
  Documents,
  Items,
  PolicyPanel,
  Story,
} from "./ClaimRecord";

const DECISION = "The agent's decision";

function payment(claim: ClaimRecord): string {
  if (claim.payment) return `Paid ${money(claim.payment.amount)}`;
  if (claim.status === "waiting_for_sign_off") {
    return "The payment is waiting for a handler's sign-off";
  }
  return "Not paid yet";
}

function DecisionPanel({
  claim,
  onSigned,
}: Readonly<{ claim: ClaimRecord; onSigned: () => void }>) {
  const decision = claim.decision;
  if (!decision) {
    return (
      <Panel title={DECISION}>
        <p className="soft">
          {claim.status === "in_progress"
            ? "The agent is working on this claim."
            : "No decision yet."}
        </p>
      </Panel>
    );
  }
  return (
    <Panel title={DECISION}>
      <p className="decision">
        {DECISION_LABELS[decision.decision]}
        {decision.payout !== null && (
          <span className="mono">{money(decision.payout)}</span>
        )}
      </p>
      <dl className="facts stacked">
        <dt>Reason</dt>
        <dd>{decision.reason}</dd>
        <dt>Policy section</dt>
        <dd>{decision.policy_section}</dd>
        <dt>Decided at</dt>
        <dd>{moment(decision.decided_at)}</dd>
        {decision.decision === "approve" && (
          <>
            <dt>Payment</dt>
            <dd>{payment(claim)}</dd>
          </>
        )}
        {claim.sign_off && (
          <>
            <dt>Sign-off</dt>
            <dd>Signed off by {claim.sign_off.name}</dd>
          </>
        )}
      </dl>
      {claim.status === "waiting_for_sign_off" && (
        <SignOff claimId={claim.claim_id} onSigned={onSigned} />
      )}
    </Panel>
  );
}

export function Claim({ claimId }: Readonly<{ claimId: string }>) {
  const {
    data: claim,
    error,
    reload,
  } = useApi<ClaimRecord>(`/api/claims/${claimId}`, 1000);
  if (error) return <p className="notice">{error}</p>;
  if (!claim) return <p className="notice">Loading the claim</p>;
  return (
    <>
      <a className="back" href="#/">
        Back to the queue
      </a>
      <div className="claim-head">
        <div>
          <p className="mono soft">{claim.claim_id}</p>
          <h1>{claim.summary}</h1>
          <p className="soft">
            {words(claim.claim_type)}, {claim.incident_location}. Incident on{" "}
            {day(claim.incident_date)}, filed on {day(claim.submitted_on)}.
          </p>
        </div>
        <StatusChip status={claim.status} />
      </div>
      <div className="columns">
        <div className="stack">
          <Story claim={claim} />
          <Items claim={claim} />
          <Documents claim={claim} />
          <PolicyPanel policyId={claim.policy_id} />
          <CustomerPanel customerId={claim.customer_id} />
        </div>
        <div className="stack side">
          <DecisionPanel claim={claim} onSigned={reload} />
          <Steps claimId={claim.claim_id} />
        </div>
      </div>
    </>
  );
}
