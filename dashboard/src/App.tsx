import { useHash } from "./hooks";
import { Claim } from "./pages/Claim";
import { Instructions } from "./pages/Instructions";
import { Queue } from "./pages/Queue";

const INSTRUCTIONS = "#/instructions";

function page(hash: string) {
  const claimId = /^#\/claims\/(.+)$/.exec(hash)?.[1];
  if (claimId) return <Claim key={claimId} claimId={claimId} />;
  if (hash === INSTRUCTIONS) return <Instructions />;
  return <Queue />;
}

export function App() {
  const hash = useHash();
  const onInstructions = hash === INSTRUCTIONS;
  return (
    <>
      <header className="top">
        <a className="brand" href="#/">
          <span className="wordmark">UnderCover</span>
          <span className="tagline">Travel insurance claims</span>
        </a>
        <nav aria-label="Pages">
          <a href="#/" aria-current={onInstructions ? undefined : "page"}>
            Queue
          </a>
          <a
            href={INSTRUCTIONS}
            aria-current={onInstructions ? "page" : undefined}
          >
            Instructions
          </a>
        </nav>
      </header>
      <main>{page(hash)}</main>
    </>
  );
}
