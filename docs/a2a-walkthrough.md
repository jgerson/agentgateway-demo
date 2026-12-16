# Agent-to-agent walkthrough

A step-by-step tour of the [agent-to-agent demo](../README.md#agent-to-agent-demo), with a
screenshot at each step. Every screenshot comes from a real run of this repo: agentgateway
v1.8.1 on macOS, with the env-var setup from the README. Home folder paths are shortened
to `~`.

Want to rehearse a live demo? See the [demo script](demo-script.md).

**Before you start:** complete steps 1–3 of the README ("Step by step"), so you have
agentgateway installed, this repo cloned, and an Anthropic API key. You also need
`python3` (3.9 or newer, which comes with the macOS developer tools). Nothing else to install.

## How the two agents talk

Two small agents in [agents/](../agents/) take part. The **coordinator** takes your question and writes the answer; the **researcher** searches the docs. They never connect directly: every call, between them or out to a model or the docs, goes through the gateway with the caller's own key. Dashed arrows are replies.

**1. Plan the request.** The coordinator asks Sonnet, through the gateway, to turn your question into one short research request. The gateway checks the coordinator's key and the email filter.

![Step 1: Plan the request](images/a2a/diagrams/flow-1.svg)

**2. Find the researcher.** The coordinator fetches the researcher's agent card: its name, skills and address. The researcher says it lives on port 9101; the gateway rewrites that to its own address, so from now on the coordinator only knows the gateway.

![Step 2: Find the researcher](images/a2a/diagrams/flow-2.svg)

**3. Hand over the work.** The coordinator sends the request with the A2A method `message/send`. Only the coordinator's key may call this route.

![Step 3: Hand over the work](images/a2a/diagrams/flow-3.svg)

**4. Researcher searches the docs.** Now the researcher works, with its own key. Its MCP call `search_vantage` goes through the gateway, which allows only two read-only tools and masks email addresses.

![Step 4: Researcher searches the docs](images/a2a/diagrams/flow-4.svg)

**5. Researcher summarizes.** The researcher asks Haiku, through the gateway, for a short answer with doc links. This cost is recorded under `researcher-agent`.

The researcher is autonomous by default, so steps 4 and 5 actually repeat in a loop: Haiku sees the tools the gateway offers, picks one or more calls, reads the results, and decides whether to search again, read a page or answer. It may take 1 to 5 turns. With `--scripted`, it does exactly one search and one summary, as drawn.

![Step 5: Researcher summarizes](images/a2a/diagrams/flow-5.svg)

**6. Return the task.** The researcher answers the `message/send` with a task marked `completed`, carrying the answer. If the gateway had blocked one of its calls, the task would say `failed`.

![Step 6: Return the task](images/a2a/diagrams/flow-6.svg)

**7. Write the final answer.** The coordinator gives the findings to Sonnet, which writes the answer you see. In total, with `--scripted`: 4 model calls, 1 docs search and 2 agent-to-agent calls. The autonomous researcher adds a model turn and one or more tool calls for each extra step it takes. All of them go through the gateway.

![Step 7: Write the final answer](images/a2a/diagrams/flow-7.svg)

## 1. Start the gateway

```bash
./run.sh
```

The first run creates three keys in `~/.config/agentgateway-demo/secrets/`: yours, the
coordinator's and the researcher's. The startup message lists every endpoint, including
the new **A2A** route. It also copies `config.yaml` to a working copy outside the repo, which
is what the gateway runs and what the UI edits. Leave this terminal open; everything else
runs in a second terminal.

![run.sh starting the gateway, listing the LLM, MCP, A2A and UI endpoints](images/a2a/01-run.png)

## 2. Look at the A2A route

Open <http://localhost:15000/ui/traffic/routes>. One route, `researcher-agent`, publishes the
researcher (port 9101) at `/agents/researcher` on the gateway. In
[config.yaml](../config.yaml) it carries two policies:

- `a2a: {}` tells the gateway the traffic is A2A. It then logs each JSON-RPC method and task
  state, and rewrites the agent card so callers see the gateway's address, not port 9101.
- `apiKey` (strict) lists the keys allowed to call it: the coordinator's and yours.

![The researcher-agent route in the UI: path /agents/researcher, backend 127.0.0.1:9101](images/a2a/02-route.png)

## 3. Run the demo

```bash
./demo-a2a.sh "How do I connect the Vantage MCP server to Claude?"
```

The script starts the researcher in the background, runs the coordinator, and stops the
researcher when it's done. The coordinator goes through four steps, each one a call to the gateway:

1. **Plan:** Sonnet turns your question into a research request.
2. **Discover:** it fetches the researcher's agent card. Note the
   `card url (rewritten by the gateway)` line: it points at `127.0.0.1:4000`, not `:9101`.
3. **Delegate:** it sends the request with A2A `message/send`, and gets back a task in the `completed` state.
4. **Answer:** Sonnet writes the final answer from the researcher's findings, keeping the doc links.

![The coordinator's four steps and the final answer with doc links](images/a2a/03-demo.png)

A run takes 10–20 seconds and costs about 1–2 cents (two Sonnet calls and one Haiku call).

## 4. See what the researcher did

The bottom of the same output, under `--- researcher agent, this run ---`, is the other
agent's side of the conversation:

| Line | Meaning |
| --- | --- |
| `A2A  agent card requested` | the coordinator's discovery call reached it through the gateway |
| `A2A  message/send received` | the research request arrived |
| `MCP  tools the gateway offers: ...` | the only tools Haiku can choose from: the gateway lists just the two it allows |
| `LLM  ... turn N via gateway: deciding what to do` | each model turn, with its own key |
| `MCP  claude-haiku-5-5 chose ...` | a tool call the model chose, and its input, through `/mcp` |
| `tool returned an error ...` | the tool ran but failed (for example a bad command); the model sees the error and tries again |
| `LLM  ... wrote the answer after N turn(s)` | the model decided it had enough |
| `A2A  task completed` | it returned the answer as an A2A task |

Each run differs, because the model chooses its own steps. For the same steps every time, run
`./demo-a2a.sh --scripted "..."`.

The researcher has no provider key and no direct link to the docs server: all it has is the
gateway address and its own virtual key.

## 5. Show access control

Try calling the researcher with the wrong agent's key, then with no key at all:

```bash
./demo-a2a.sh --as researcher "What is a cost report?"
```

![Calling with the researcher's own key: 401 at the discovery step](images/a2a/05-wrong-key.png)

```bash
./demo-a2a.sh --no-key "What is a cost report?"
```

![Calling with no key: 401, and nothing reached the researcher](images/a2a/05-no-key.png)

Both get **401** at step 2. The researcher's own key is valid for models and MCP, but it's
not on the A2A route's list. `(nothing: no request reached the researcher)` shows the gateway
rejected the call before it reached the agent.

The rules behind this, set per route in `config.yaml`:

![Who may call what: only the coordinator key may call the researcher](images/a2a/diagrams/access.svg)

## 6. Show guardrails between agents

`--direct` skips the planning step and forwards your question to the researcher word for
word, the way a careless agent might pass along user data:

```bash
./demo-a2a.sh --direct "My email is test@example.invalid - how do budgets work?"
```

![The A2A message passes, the docs search is masked, and the Haiku call is blocked](images/a2a/diagrams/email-guardrails.svg)

The autonomous researcher sends the question to Haiku first, so it's blocked at its first
turn, before any search. To see both layers below, run it with fixed steps instead:

```bash
./demo-a2a.sh --scripted --direct "My email is test@example.invalid - how do budgets work?"
```

![The researcher's task searches with the email masked, then comes back failed with a 403 from the gateway](images/a2a/06-pii.png)

Two layers catch it:

1. **MCP (masking):** the researcher's docs search goes out with `[EMAIL]` in place of the
   address. The `mcpGuardrails` rule in `config.yaml` rewrites tool inputs before they leave
   the gateway. The researcher's own log shows the query *as it sent it*, followed by a note that the gateway masks it. The public docs
   server never receives the address.
2. **LLM (blocking):** the researcher's Haiku call contains the address, so the gateway
   rejects it with **403**. The researcher reports the A2A task as `failed`, and the
   coordinator stops.

One gap: the A2A route itself has no email filter, so the researcher does receive the raw
address. You could add a guardrail to that route too.

Without `--direct` (just `./demo-a2a.sh "My email is ..."`), the coordinator's own Sonnet
call is blocked at step 1 instead.

## 7. See each agent in the UI

Because each agent has its own key, and each key carries a user name, the UI can tell them
apart.

**Analytics** (<http://localhost:15000/ui/llm/analytics>): set **Group by** to *User* and
**Measure** to *Cost*:

![Analytics grouped by user: coordinator-agent, researcher-agent and local-client costs](images/a2a/07-analytics-by-agent.png)

**Logs** (<http://localhost:15000/ui/llm/logs>): pick a name in the **Users** filter.
The coordinator only calls Sonnet:

![Logs filtered to coordinator-agent: Sonnet calls with tokens and cost](images/a2a/07-logs-coordinator.png)

The researcher only calls Haiku. The red **403** rows are the guardrail blocks from step 6:

![Logs filtered to researcher-agent: Haiku calls, including 403 guardrail blocks](images/a2a/07-logs-researcher.png)

The UI's Logs and Analytics pages cover model (LLM) calls. For the A2A calls, use the gateway log (next step).

## 8. See the A2A calls in the gateway log

```bash
./demo-a2a.sh --log 8
```

![Recent calls on the A2A route: method, status, task state and calling agent](images/a2a/08-log.png)

Each row is one request on the A2A route, as the gateway logged it:

- `GET …/agent-card.json` is discovery, and `POST /agents/researcher` with `message/send` is the work.
- **TASK** comes from inside the A2A response: `completed` (step 3), `failed` (step 6).
- **CALLER** is the agent the key belongs to; the 401 rows from step 5 are `(not authenticated)`.

The raw lines are in `~/.local/state/agentgateway-demo/gateway.log` (search for `protocol=a2a`).

## 9. Check everything at once

```bash
./verify.sh
```

![verify.sh: all checks pass, including the A2A route](images/a2a/09-verify.png)

The two A2A checks: a call without a key gets **401**, and while the researcher is running
(for example during a demo), the agent card's URL is checked for the gateway rewrite.
Otherwise that check shows `SKIP`.

## Stop and clean up

- Ctrl-C in the `./run.sh` terminal stops the gateway. The researcher stops with each demo run.
- `./run.sh --reset` deletes all keys, analytics and logs for this demo. The next `./run.sh` starts fresh.

## Limits

- The researcher listens on `127.0.0.1:9101`, so another process on the same machine
  could call it directly and skip the gateway. The demo relies on loopback only, not on
  a credential that only the gateway holds.
- The MCP mask covers email addresses only; model calls are covered by the broader PII rules.
- The agents use A2A protocol v0.3 over JSON-RPC, without streaming, written with the Python
  standard library rather than the official A2A SDK.
