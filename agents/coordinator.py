"""Coordinator: takes your question, delegates research to the Docs Researcher over
A2A, and writes the final answer. Every hop goes through agentgateway:

  you -> coordinator --LLM (Sonnet)--> gateway            plan the research request
                     --A2A----------> gateway -> researcher  (researcher: MCP + LLM)
                     --LLM (Sonnet)--> gateway            write the final answer

Run:  python3 agents/coordinator.py "How do I connect the Vantage MCP server to Claude?"
      python3 agents/coordinator.py --as researcher "..."   # call A2A with the wrong key (401)
      python3 agents/coordinator.py --no-key "..."          # call A2A with no key (401)
      python3 agents/coordinator.py --direct "..."          # forward the question unplanned
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gateway import GATEWAY, GatewayError, a2a_agent_card, a2a_send, ask_claude, load_key, task_text  # noqa: E402

MODEL = os.environ.get("COORDINATOR_MODEL", "claude-sonnet-5-5")
RESEARCHER = GATEWAY + "/agents/researcher"
DEFAULT_QUESTION = "How do I connect the Vantage MCP server to Claude, and what can it do?"


def step(n, msg):
    print("\n[coordinator] %d. %s" % (n, msg), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("question", nargs="?", default=DEFAULT_QUESTION)
    ap.add_argument("--as", dest="as_agent", default="coordinator",
                    help="whose key to use for the A2A call (default: coordinator)")
    ap.add_argument("--no-key", action="store_true", help="call the researcher without a key")
    ap.add_argument("--direct", action="store_true",
                    help="skip planning and forward the question to the researcher as-is")
    args = ap.parse_args()

    key = load_key("coordinator")
    a2a_key = None if args.no_key else load_key(args.as_agent)
    started = time.time()
    print("[coordinator] question: %s" % args.question)

    try:
        if args.direct:
            step(1, "Skipping planning: forwarding the question as-is (--direct)")
            brief = args.question
        else:
            step(1, "Planning with %s (LLM via gateway)" % MODEL)
            brief = ask_claude(
                key, MODEL,
                "You coordinate a documentation researcher. Rewrite the user's question as one "
                "short, specific research request (one sentence). Reply with the request only.",
                args.question, max_tokens=1500,
            ).strip()
            print("    research request: %s" % brief)

        step(2, "Discovering the researcher (A2A agent card via gateway)")
        card = a2a_agent_card(a2a_key, RESEARCHER)
        print("    %s: %s" % (card["name"], card["description"]))
        print("    skills: %s" % ", ".join(s["name"] for s in card.get("skills", [])))
        print("    card url (rewritten by the gateway): %s" % card["url"])

        step(3, "Delegating to the researcher (A2A message/send via gateway)")
        task = a2a_send(a2a_key, card["url"], brief)
        state = task["status"]["state"]
        findings = task_text(task)
        print("    task %s: %s" % (task["id"][:8], state))
        if state != "completed":
            print("    %s" % findings)
            return 1

        step(4, "Writing the answer with %s (LLM via gateway)" % MODEL)
        answer = ask_claude(
            key, MODEL,
            "You answer the user's question using the researcher's findings. Keep the doc "
            "links. Be brief and practical.",
            "Question: %s\n\nResearcher findings:\n%s" % (args.question, findings),
        )
    except GatewayError as e:
        print("    gateway said no -> %s" % e)
        return 1

    print("\n" + "=" * 72 + "\n" + answer.strip() + "\n" + "=" * 72)
    print("[coordinator] done in %.1fs. See the calls per agent in the UI: "
          "http://localhost:15000/ui/llm/logs" % (time.time() - started))
    return 0


if __name__ == "__main__":
    sys.exit(main())
