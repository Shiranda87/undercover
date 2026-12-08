import { Fragment } from "react";
import type { Claim, Customer, Policy } from "../api";
import { day, limit, money, words } from "../format";
import { useApi } from "../hooks";
import { Panel } from "../Panel";

type ClaimProps = Readonly<{ claim: Claim }>;

export function Story({ claim }: ClaimProps) {
  return (
    <Panel title="The customer's story">
      <p className="prose">{claim.story}</p>
    </Panel>
  );
}

export function Items({ claim }: ClaimProps) {
  return (
    <Panel title="Items claimed">
      <table>
        <thead>
          <tr>
            <th>Item</th>
            <th>Category</th>
            <th className="amount">Amount</th>
          </tr>
        </thead>
        <tbody>
          {claim.items.map((item) => (
            <tr key={item.description}>
              <td>{item.description}</td>
              <td>{words(item.category)}</td>
              <td className="mono amount">{money(item.amount)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <th colSpan={2} scope="row">
              Amount claimed
            </th>
            <td className="mono amount">{money(claim.amount_claimed)}</td>
          </tr>
        </tfoot>
      </table>
    </Panel>
  );
}

export function Documents({ claim }: ClaimProps) {
  return (
    <Panel title="Documents">
      <ul className="documents">
        {claim.documents.map((document) => (
          <li key={document.name} className="inset">
            <p>
              <strong>{document.name}</strong>
              <span className="soft kind">{words(document.type)}</span>
            </p>
            <p>{document.content}</p>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

export function PolicyPanel({ policyId }: Readonly<{ policyId: string }>) {
  const { data: policy, error } = useApi<Policy>(`/api/policies/${policyId}`);
  if (!policy) {
    return (
      <Panel title="Policy">
        <p className="soft">{error ?? "Loading the policy"}</p>
      </Panel>
    );
  }
  const limits = Object.entries(policy.limits)
    .filter(([name]) => name !== "plan" && name !== "name")
    .map(([name, value]) => limit(name, value));
  return (
    <Panel title="Policy">
      <dl className="facts">
        <dt>Policy</dt>
        <dd className="mono">{policy.policy_id}</dd>
        <dt>Plan</dt>
        <dd>{policy.limits.name}</dd>
        <dt>Add-ons</dt>
        <dd>{policy.add_ons.map(words).join(", ") || "None"}</dd>
        <dt>Bought</dt>
        <dd>{day(policy.purchased_on)}</dd>
        <dt>Trip</dt>
        <dd>
          {policy.trip.destination}, {day(policy.trip.departs_on)} to{" "}
          {day(policy.trip.returns_on)}
        </dd>
        <dt>Trip cost</dt>
        <dd className="mono">{money(policy.trip.trip_cost)}</dd>
        <dt>Travelers</dt>
        <dd>{policy.travelers.join(", ")}</dd>
      </dl>
      <h3>Plan limits</h3>
      <dl className="facts">
        {limits.map(([label, value]) => (
          <Fragment key={label}>
            <dt>{label}</dt>
            <dd className="mono">{value}</dd>
          </Fragment>
        ))}
      </dl>
    </Panel>
  );
}

export function CustomerPanel({
  customerId,
}: Readonly<{ customerId: string }>) {
  const { data: customer, error } = useApi<Customer>(
    `/api/customers/${customerId}`,
  );
  if (!customer) {
    return (
      <Panel title="Customer">
        <p className="soft">{error ?? "Loading the customer"}</p>
      </Panel>
    );
  }
  return (
    <Panel title="Customer">
      <p>
        {customer.name}, a customer since {day(customer.customer_since)}
      </p>
      <h3>Earlier claims</h3>
      {customer.previous_claims.length === 0 && (
        <p className="soft">No earlier claims</p>
      )}
      {customer.previous_claims.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Filed</th>
              <th>Type</th>
              <th>Summary</th>
              <th>Outcome</th>
              <th className="amount">Paid</th>
            </tr>
          </thead>
          <tbody>
            {customer.previous_claims.map((earlier) => (
              <tr key={earlier.claim_id}>
                <td className="brief">{day(earlier.filed_on)}</td>
                <td className="brief">{words(earlier.claim_type)}</td>
                <td>{earlier.summary}</td>
                <td>{words(earlier.outcome)}</td>
                <td className="mono amount">{money(earlier.amount_paid)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Panel>
  );
}
