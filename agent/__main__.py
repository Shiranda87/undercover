"""Work the queue with the UnderCover Agent: uv run -m agent [--max 5 | CLM-1001]"""

import argparse

from agent.main import work_claim
from agent.queue_agent import work_queue


def main(args: list[str] | None = None) -> None:
    """Work the claim named on the command line, or the queue up to a cap."""
    parser = argparse.ArgumentParser(prog="uv run -m agent")
    parser.add_argument("claim_id", nargs="?", help="work this one claim")
    parser.add_argument("--max", type=int, help="work at most this many claims")
    options = parser.parse_args(args)
    if options.claim_id:
        print(work_claim(options.claim_id))
    else:
        work_queue(options.max)


if __name__ == "__main__":
    main()
