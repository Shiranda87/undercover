import type { QueueRow, Status } from "../api";
import { STATUS_LABELS, decided, money, words } from "../format";
import { useApi } from "../hooks";
import { StatusChip } from "../StatusChip";

const STATUSES: Status[] = [
  "waiting",
  "in_progress",
  "waiting_for_sign_off",
  "decided",
];

function Counts({ queue }: Readonly<{ queue: QueueRow[] }>) {
  return (
    <ul className="counts">
      {STATUSES.map((status) => (
        <li key={status} className="panel count">
          <span className="count-number">
            {queue.filter((row) => row.status === status).length}
          </span>
          <span className="count-label">
            <span className={`dot ${status}`} />
            {STATUS_LABELS[status]}
          </span>
        </li>
      ))}
    </ul>
  );
}

function Row({ row }: Readonly<{ row: QueueRow }>) {
  return (
    <tr>
      <td>
        <a className="mono" href={`#/claims/${row.claim_id}`}>
          {row.claim_id}
        </a>
      </td>
      <td className="brief">{row.customer}</td>
      <td className="brief">{words(row.claim_type)}</td>
      <td>{row.summary}</td>
      <td className="mono amount">{money(row.amount_claimed)}</td>
      <td>
        <StatusChip status={row.status} />
      </td>
      <td className="brief">
        {row.decision ? decided(row.decision, row.payout) : ""}
      </td>
    </tr>
  );
}

export function Queue() {
  const { data: queue, error } = useApi<QueueRow[]>("/api/claims", 2000);
  if (error) return <p className="notice">{error}</p>;
  if (!queue) return <p className="notice">Loading the queue</p>;
  return (
    <>
      <h1>Claims queue</h1>
      <Counts queue={queue} />
      <section className="panel">
        <table>
          <thead>
            <tr>
              <th>Claim</th>
              <th>Customer</th>
              <th>Type</th>
              <th>Summary</th>
              <th className="amount">Claimed</th>
              <th>Status</th>
              <th>Decision</th>
            </tr>
          </thead>
          <tbody>
            {queue.map((row) => (
              <Row key={row.claim_id} row={row} />
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}
