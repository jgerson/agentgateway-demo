# Demo script: two agents through one gateway

A presenter's script for the [agent-to-agent demo](../README.md#agent-to-agent-demo), for an
audience of platform engineers. It takes about **12 minutes** plus questions. The
[walkthrough](a2a-walkthrough.md) has the same flow with screenshots, if you'd rather present
from a page.

## The one idea to land

> Model calls, tool calls and agent-to-agent calls all go through one gateway. Each agent
> has its own identity, its own permissions and its own cost line, and no agent holds a
> provider key.

Everything below shows one part of that sentence. If you run short on time, keep segments
2, 3 and 6.

## Key points to make

| Point | Shown in |
| --- | --- |
| Agents find each other through the gateway, never directly | Segment 2 (rewritten card url) |
| Each agent has its own key, and the gateway decides who may call whom | Segment 4 |
| Data rules apply between agents, not just at the edge | Segment 5 |
| Cost and logs are per agent, with no extra code in the agents | Segments 6 and 7 |
| Rules live in gateway config, not in agent code | Segment 4 (same code, different key) |
| An autonomous agent can only choose from what the gateway allows | Segment 3 (the researcher's tool choices) |

## Before the audience arrives (10 minutes ahead)

1. **Terminal 1:** start the gateway with `./run.sh`. Leave it running.
2. **Terminal 2:** `cd` into the repo. Make the font large (at least 18 pt).
3. **Check it works:** `./verify.sh` should show every check passing.
4. **Warm up:** run `./demo-a2a.sh` once, so Analytics has data and nothing is slow the
   first time.
5. **Browser tabs**, all at http://localhost:15000/ui:
   - **Traffic > Routes**
   - **LLM > Analytics**, with Group by set to *User* and Measure to *Cost*
   - **LLM > Logs**
6. **Have open:** [the step diagrams](a2a-walkthrough.md#how-the-two-agents-talk) and
   [config.yaml](../config.yaml), scrolled to `routes:`.
7. Close anything that shows keys: the `secrets/` folder, your shell history, your password manager.

Each full run costs about 1–2 cents in API usage.

**The researcher is autonomous:** it decides its own searches, so each run looks a little
different and takes 15–25 seconds. If anything misbehaves live, add `--scripted` to any
command below: the researcher then does exactly one search and one summary, every time.

## Segment 1: The setup (1 minute)

**Show:** the architecture diagram at the top of the [README](../README.md#what-you-get).

**Say:**
- "There's one gateway on this laptop. Behind it: Claude models, a public docs MCP server, and an agent."
- "Two small agents: a coordinator that takes questions and writes answers, and a researcher that searches docs. Each has its own key. Neither has an Anthropic key."

## Segment 2: The route (1 minute)

**Show:** **Traffic > Routes** in the UI, then the `routes:` section of `config.yaml`.

**Say:**
- "This route sends `/agents/researcher` to the agent on port 9101."
- "`a2a: {}` tells the gateway this is agent-to-agent traffic, so it understands the protocol instead of just passing bytes."
- "The key list says only the coordinator may call it."

## Segment 3: The main run (3 minutes)

**Do:**

```bash
./demo-a2a.sh "How do I connect the Vantage MCP server to Claude?"
```

**Point out each step as it prints** (step diagrams 1–7 in the walkthrough match this):

1. **Planning:** "The coordinator asks Sonnet to turn the question into a research request. Through the gateway, with the coordinator's key."
2. **Discovering:** point at `card url (rewritten by the gateway)`.
   "The researcher says its address is port 9101. The gateway rewrote it to its own address. The coordinator never learns where the agent really runs, so it can't go around the gateway."
3. **Delegating:** "It sends the work with the A2A method `message/send`. Task comes back `completed`."
4. **The answer:** "Sonnet writes it from the researcher's findings, with doc links."

Then scroll to `--- researcher agent, this run ---`. This is the autonomous part:
- Point at `tools the gateway offers`: "The researcher is a real agent. Haiku decides what to do, but it can only choose from the tools the gateway lists, and the gateway only lists two read-only ones."
- Point at each `chose ...` line: "Nobody wrote these searches. The model picked them, read the results and decided what to look at next." If a `tool returned an error` line appears, say: "It made a mistake, saw the error and corrected itself."
- Point at `wrote the answer after N turn(s)`: "It decided when it had enough. There's a cap of 5 turns, so it can't loop forever."
- "Every one of those choices went through the gateway with the researcher's own key."

**Key line:** "You can't predict which calls an autonomous agent will make. That's why the controls sit in the gateway: every call it chose went through the gateway and is tied to the agent that made it."

## Segment 4: Access control (1 minute)

**Do:**

```bash
./demo-a2a.sh --as researcher "What is a cost report?"
```

**Point out:** `401` at step 2.

**Say:** "Same code, different key. The researcher's key works for models and tools, but it isn't allowed to call other agents. The rule is in gateway config, not in the agent."

**Optional:** run it again with `--no-key` instead. Also 401, and the output says nothing reached the researcher.

## Segment 5: Guardrails between agents (2 minutes)

Use `--scripted` here. The autonomous researcher sends the question to its model first, so it's
blocked straight away and you never see the masking. The scripted one searches first, which
shows both layers.

**Do:**

```bash
./demo-a2a.sh --scripted --direct "My email is test@example.invalid - how do budgets work?"
```

**Say first:** "`--direct` makes the coordinator pass the user's message along word for word, like a careless agent would. I'm switching the researcher to fixed steps so we can see each layer."

**Point out:**
- Task comes back `failed` with a **403**.
- In the researcher's lines: the search went out, with the note that the gateway masks the email as `[EMAIL]`. "The public docs server never saw the address."
- `FAIL gateway answered 403`: "The model call with the email was blocked outright."

**Optional:** run it without `--scripted`. The researcher fails at its first turn: "An
autonomous agent never even got the chance to choose a tool."

**Be ready for:** "But the researcher's log shows the email." The log records the query
as the agent sent it; the gateway masks it after that. And yes, the researcher did receive
the raw address, because the A2A route itself has no email filter. That's a choice, and one
more guardrail on the route would close it.

## Segment 6: Cost per agent (2 minutes)

**Show:** **LLM > Analytics**, grouped by *User*, measuring *Cost*.

**Say:** "Separate cost lines for `coordinator-agent` and `researcher-agent`. The agents don't report anything. The gateway knows who called because of the key."

**Then show:** **LLM > Logs**, filtered by *Users* to `researcher-agent`.
- "Only Haiku calls. The red rows are the 403s from the last segment."
- Switch the filter to `coordinator-agent`: "Only Sonnet."

## Segment 7: The audit trail (1 minute)

**Do:**

```bash
./demo-a2a.sh --log 8
```

**Say:**
- "Every agent-to-agent call, with the method, the task outcome and who called."
- "Rejected calls are here too, as `(not authenticated)`."
- "Note the last row: HTTP 200, but the task `failed`. A normal HTTP log would call that a success. The gateway reads the A2A response, so it can tell."

Times are in UTC.

## Close (30 seconds)

> "Three kinds of traffic, one gateway. Each agent has its own identity, permissions and
> cost line, and no agent holds a provider key. All of it is config."

## Likely questions

| Question | Answer |
| --- | --- |
| Do the agents need changes to work with the gateway? | No. They only need the gateway's address and a key. Rules, logging and cost tracking are all in the gateway. |
| Could the coordinator call port 9101 directly? | On this laptop, yes: it's a demo on one machine. In a real setup the agent would only be reachable from the gateway's network. The card rewrite means a well-behaved client never learns the direct address. |
| Are these real autonomous agents? | The researcher is: Haiku chooses its own tool calls in a loop, capped at 5 turns. The coordinator follows fixed steps, to keep the story easy to follow. Making it autonomous changed only agent code, plus one guardrail setting (next row). |
| Did anything change in the gateway for autonomy? | One thing. The phone number detector matched dates like `2024-01-01` in docs the agent read, and failed its runs. Phone numbers are now masked instead of rejected. A good example of why guardrails need tuning once agents choose what they read. |
| Which A2A version? | v0.3, JSON-RPC, `message/send`. The gateway also handles v1.0 agent cards. |
| What does a run cost? | About 1–2 cents. |
| Can I change the rules without editing files? | Yes. Everything is editable in the UI, for example **LLM > Guardrails**. Changes apply at once and are saved to a working copy of the config outside the repo. |
| Is this production-ready? | No. It's a local demo: loopback only, keys in local files, no TLS. |

## If something goes wrong

| Symptom | Fix |
| --- | --- |
| `gateway is not running` | Start `./run.sh` in terminal 1. |
| 401 on the main run | Keys changed since the gateway started. Restart `./run.sh`. |
| `environment variable not found` in the gateway output | Same: restart `./run.sh`. |
| Very slow or timeouts | The Anthropic API or the docs server is slow. Run it again with `--scripted`, or present from the [walkthrough](a2a-walkthrough.md) screenshots. |
| The researcher wanders or gives a weak answer | Run it again, or add `--scripted`. |
| Analytics is empty | Runs from this session haven't arrived yet. Refresh, or widen the time range. |
| Anything else | `./verify.sh` shows which part is broken. |

## Afterwards

- Stop the gateway with Ctrl+C in terminal 1.
- `./run.sh --reset` deletes this demo's keys, analytics and logs (not the repo). The next
  `./run.sh` creates new keys.
