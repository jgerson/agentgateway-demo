# agentgateway-demo

A personal hobby project: a small, repeatable local setup of the open-source
[agentgateway](https://agentgateway.dev) in front of the Claude API and a public
docs MCP server. Delete it and bring it back at any time with one command.

**Target:** OSS agentgateway · standalone configuration · native binary · tested with v1.8.1 on macOS (Apple silicon).
Docs: <https://agentgateway.dev/docs/standalone/latest/>

Not affiliated with agentgateway, Anthropic or Vantage. Nothing here is production-hardened.

## What you get

![Architecture: your tools and two agents call one local agentgateway, which routes LLM, MCP and A2A traffic and logs every call](docs/images/architecture.svg)

| Feature | How |
| --- | --- |
| Two Claude models | `llm.models` in [config.yaml](config.yaml) |
| One virtual key for every client | `llm.policies.apiKey` and `mcp.policies.apiKey`, `mode: strict`; only the SHA-256 hash is in config |
| Read-only docs MCP | `mcpAuthorization` allows `search_vantage` and `query_docs_filesystem_vantage`, nothing else |
| PII guardrails | built-in regex detectors reject a request or reply with an email, card, SSN or SIN, and mask phone numbers |
| Analytics and logs with cost | SQLite database outside the repo; metadata only, prompts are not stored |
| Email masking for MCP | `mcpGuardrails` CEL processors replace emails in tool inputs with `[EMAIL]` |
| Agent-to-agent (A2A) | a `routes` entry with the `a2a` policy and its own key list; see [the A2A demo](#agent-to-agent-demo) |
| Local only | gateway on `127.0.0.1:4000`, UI on `localhost:15000` |

## No secrets in this repo

Everything secret or generated lives **outside** the repo:

| What | Where | Created by |
| --- | --- | --- |
| Anthropic API key | your shell (`ANTHROPIC_API_KEY`), or the working config in `--ui` mode | you |
| Virtual key (raw) | `~/.config/agentgateway-demo/secrets/virtual-key` (mode 600) | `run.sh`, first run |
| Session key for MCP | `~/.config/agentgateway-demo/secrets/session-key` (mode 600) | `run.sh`, first run |
| Demo agents' keys | `~/.config/agentgateway-demo/secrets/{coordinator,researcher}-key` (mode 600) | `run.sh`, first run |
| Working config (what the UI edits) | `~/.local/state/agentgateway-demo/config.yaml` or `config.ui.yaml` (mode 600) | `run.sh`, copied from the repo |
| Analytics DB, gateway log | `~/.local/state/agentgateway-demo/` (mode 700) | agentgateway |

The configs only reference variables (`$ANTHROPIC_API_KEY`, `${AGW_VIRTUAL_KEY_HASH}`,
`${AGW_COORDINATOR_KEY_HASH}`, `${AGW_RESEARCHER_KEY_HASH}`, `${AGW_STATE_DIR}`), which `run.sh` sets at start-up. The gateway runs on a **working copy** of the config outside
the repo, so nothing saved in the UI, including a key typed into it, can reach the repo. `.gitignore` and a pre-commit hook in
[.githooks/](.githooks/pre-commit) act as a second line of defense:

```bash
git config core.hooksPath .githooks
```

## Step by step

### 1. Install agentgateway

Follow the [binary install guide](https://agentgateway.dev/docs/standalone/latest/documentation/setup/install/binary/), then check the version:

```bash
agentgateway --version
```

You also need `openssl`, `shasum` and `curl`. All three ship with macOS.

### 2. Clone

```bash
git clone https://github.com/jgerson/agentgateway-demo.git
```

```bash
cd agentgateway-demo && git config core.hooksPath .githooks
```

### 3. Start, choosing where the Anthropic key comes from

**Option A: environment variable** (the key stays in your shell)

```bash
export ANTHROPIC_API_KEY=...   # or leave it unset and run.sh will ask for it, hidden
```

```bash
./run.sh
```

**Option B: enter the key in the UI** (models and key saved in the local database, not the file)

```bash
./run.sh --ui
```

Open <http://localhost:15000/ui/llm/models>. The list starts empty:

![Empty model list in UI mode](docs/images/ui-mode-models-empty.png)

Click **Add model** and enter, for each model:

1. **Provider:** Anthropic
2. **Name** and **Model:** `claude-haiku-5-5` (then repeat for `claude-sonnet-5-5`)
3. **API key:** your Anthropic key

Your models and key are saved in the working config
(`~/.local/state/agentgateway-demo/config.ui.yaml`, mode 600) and survive restarts. The repo
files are never changed.

### Editing in the UI

Everything in the UI is editable in both modes: models, guardrails, virtual keys, MCP servers
and policies, routes. Here's how it works:

- On first start, `run.sh` copies [config.yaml](config.yaml) (or [config.ui.yaml](config.ui.yaml)
  with `--ui`) to `~/.local/state/agentgateway-demo/`, and runs the gateway on that copy with
  `storage: mode: file`.
- When you save in the UI, the gateway writes the change into that copy and applies it at once.
  It changes only the lines you edited, and keeps comments and `${...}` references.
- Your edits survive restarts. If the repo's config changes (for example after `git pull`),
  `run.sh` picks it up on the next start, unless the copy has UI edits. Then it keeps your
  copy and tells you.

```bash
diff config.yaml ~/.local/state/agentgateway-demo/config.yaml   # what you changed in the UI
./run.sh --reset-config                                         # start again from the repo's version
```

To keep a UI change for good, copy it into the repo's config file and commit it (never a key).

Either way, `run.sh` prints the endpoints and keeps the gateway in the foreground. Stop it with Ctrl-C.

### 4. Check it

In a second terminal:

```bash
./verify.sh
```

```text
PASS  LLM without key is rejected (401)
PASS  LLM with virtual key (claude-haiku-5-5) (200)
PASS  PII guardrail blocks a prompt with an email (403)
PASS  MCP without key is rejected (401)
PASS  MCP initialize with key (ok)
PASS  MCP tools limited to read-only (...)
```

`./verify.sh claude-sonnet-5-5` checks the other model. Each run sends one tiny real request.

### 5. Look around the UI

<http://localhost:15000/ui> (no login; it only listens on loopback).

| | |
| --- | --- |
| **Models**: both Claude models, served through one gateway ![Models](docs/images/models.png) | **Virtual API Keys**: one hashed key; the raw value is never shown ![Virtual keys](docs/images/virtual-keys.png) |
| **Guardrails**: PII detectors on request and response ![Guardrails](docs/images/guardrails.png) | **MCP servers**: the public docs server ![MCP servers](docs/images/mcp-servers.png) |
| **MCP policies**: authorization (2 allowed tools) and CORS ![MCP policies](docs/images/mcp-policies.png) | **Client Setup**: ready-made snippets per SDK ![Client setup](docs/images/client-setup.png) |
| **Analytics**: tokens and cost over time ![Analytics](docs/images/analytics.png) | **Logs**: every call with status, user, tokens and cost ![Logs](docs/images/logs.png) |

The Chat Playground and Tool Playground need the virtual key. Paste the output of
`./run.sh --copy-key` (macOS clipboard) into their key field.

## Reaching the gateway from your tools

Every client uses the same virtual key as a **Bearer** token. `x-api-key` is rejected.

```bash
export AGW_KEY="$(cat ~/.config/agentgateway-demo/secrets/virtual-key)"
```

### curl

```bash
curl -s http://127.0.0.1:4000/v1/messages -H "Authorization: Bearer $AGW_KEY" -H 'content-type: application/json' -d '{"model":"claude-haiku-5-5","max_tokens":200,"messages":[{"role":"user","content":"What does an AI gateway do?"}]}'
```

### Anthropic SDK (Python)

```python
import os, anthropic
client = anthropic.Anthropic(base_url="http://127.0.0.1:4000", auth_token=os.environ["AGW_KEY"])
print(client.messages.create(model="claude-sonnet-5-5", max_tokens=200,
      messages=[{"role": "user", "content": "Hello"}]).content[0].text)
```

### OpenAI-compatible SDKs and tools

Base URL `http://127.0.0.1:4000/v1`, API key `$AGW_KEY`, model `claude-haiku-5-5` or `claude-sonnet-5-5`.

### Claude Code

Model traffic (use `ANTHROPIC_AUTH_TOKEN`, which sends a Bearer header, not `ANTHROPIC_API_KEY`):

```bash
ANTHROPIC_BASE_URL=http://127.0.0.1:4000 ANTHROPIC_AUTH_TOKEN="$AGW_KEY" claude
```

Docs MCP server through the gateway:

```bash
claude mcp add --transport http vantage-docs-gw http://127.0.0.1:4000/mcp --header "Authorization: Bearer $AGW_KEY"
```

### Any MCP client

Streamable HTTP at `http://127.0.0.1:4000/mcp`, header `Authorization: Bearer <virtual key>`.
`tools/list` returns only the two allowed tools.

### Sandboxes and containers

The gateway binds to `127.0.0.1`, so it is reachable only from the same machine:

- **Sandboxed processes on the host** (for example an agent sandbox that limits network
  access): allow `127.0.0.1:4000` / `localhost:4000` in the sandbox's network allowlist, then
  use the settings above.
- **Docker Desktop containers:** use `http://host.docker.internal:4000` as the base URL and
  pass the key in, for example `docker run -e AGW_KEY ...`. Docker Desktop forwards that name to
  the host. *Not yet tested in this repo.*
- **Other machines:** out of scope. Exposing it would need a non-loopback `bindAddress`,
  TLS and a firewall. Keep the UI on loopback.

## Agent-to-agent demo

> New to it? Follow the [screenshot walkthrough](docs/a2a-walkthrough.md). Presenting it?
> Use the [demo script](docs/demo-script.md).

Two small agents talk to each other over [A2A](https://github.com/a2aproject/A2A), and
**every hop goes through the gateway**: agent to agent, agent to model, agent to tool.

```text
 you ─▶ Coordinator ──A2A──▶ gateway /agents/researcher ──▶ Docs Researcher (127.0.0.1:9101)
          │                                                   │
          ├─ LLM: Sonnet plans + writes the answer ──▶ gateway ◀─ LLM: Haiku decides each step
          │                                                   │
          │                                    gateway /mcp ◀─ MCP: the docs tools it chooses
          ▼
   every call is logged with the calling agent's name, tokens and cost
```

- [agents/coordinator.py](agents/coordinator.py) plans a research request, finds the
  researcher from its agent card, delegates over A2A (`message/send`), and writes the answer.
- [agents/researcher.py](agents/researcher.py) is an A2A server (protocol v0.3, JSON-RPC) and
  an **autonomous** agent: Haiku gets the docs tools the gateway offers and decides itself what
  to search and read, for up to 5 turns, then answers. `--scripted` switches it to fixed steps
  (one search, one summary) for a predictable run.
- Both are Python standard library only (3.9+), so there is nothing to install. Each agent
  has **its own virtual key**, created by `run.sh`.
- The gateway side is one route (UI: **Traffic > Routes**) with the `a2a` and `apiKey` policies:

![The researcher-agent route in the UI](docs/images/a2a/02-route.png)

With the gateway running (`./run.sh`), in a second terminal:

```bash
./demo-a2a.sh
```

```text
[coordinator] 1. Planning with claude-sonnet-5-5 (LLM via gateway)
    research request: Find the official Vantage documentation on connecting the Vantage MCP server to Claude ...
[coordinator] 2. Discovering the researcher (A2A agent card via gateway)
    Docs Researcher: Researches the public Vantage documentation, choosing its own searches, and answers with cited links.
    card url (rewritten by the gateway): http://127.0.0.1:4000/agents/researcher
[coordinator] 3. Delegating to the researcher (A2A message/send via gateway)
    task 6e614a55: completed
[coordinator] 4. Writing the answer with claude-sonnet-5-5 (LLM via gateway)
========================================================================
<answer with doc links>
========================================================================
--- researcher agent, this run ---
[researcher] A2A  message/send received: 'Find the official Vantage documentation ...'
[researcher] MCP  tools the gateway offers: search_vantage, query_docs_filesystem_vantage
[researcher] LLM  claude-haiku-5-5 turn 1 via gateway: deciding what to do
[researcher] MCP  claude-haiku-5-5 chose search_vantage {"query": "..."}
[researcher] LLM  claude-haiku-5-5 turn 2 via gateway: deciding what to do
[researcher] MCP  claude-haiku-5-5 chose query_docs_filesystem_vantage {"command": "cat /vantage_mcp.mdx"}
[researcher] LLM  claude-haiku-5-5 turn 3 via gateway: deciding what to do
[researcher] LLM  claude-haiku-5-5 wrote the answer after 3 turn(s)
[researcher] A2A  task completed
```

Ask your own question with `./demo-a2a.sh "How do budgets work?"`. A run costs about 1–2 cents (two Sonnet calls, and a few Haiku turns at about a tenth of a cent each). Each run differs, because the researcher chooses its own steps; add `--scripted` for the same steps every time.

**Step-by-step with screenshots:** [docs/a2a-walkthrough.md](docs/a2a-walkthrough.md)

### Things to show

| Try | What happens | Why |
| --- | --- | --- |
| `./demo-a2a.sh` | the whole chain works; the card's `url` points at the gateway, not port 9101 | `a2a: {}` route policy rewrites the agent card |
| `./demo-a2a.sh --as researcher "..."` | 401 at step 2 | the A2A route only accepts the coordinator's key (and your local key) |
| `./demo-a2a.sh --no-key "..."` | 401 at step 2 | `apiKey` `mode: strict` on the route |
| `./demo-a2a.sh "my email is a@b.example ..."` | 403 at step 1 | LLM guardrail stops the coordinator's own model call |
| `./demo-a2a.sh --direct "my email is a@b.example ..."` | researcher's task comes back `failed` (403) | the question goes straight to the other agent, and its first model turn is blocked |
| `./demo-a2a.sh --scripted --direct "my email is a@b.example ..."` | same, one step later | the scripted researcher searches first: its docs search gets `[EMAIL]` instead of the address, then its model call is blocked |
| UI **Logs** / **Analytics**, filter or group by user | `coordinator-agent` vs `researcher-agent` calls, tokens, cost | each agent has its own key, and its metadata names the user |

The gateway log (`~/.local/state/agentgateway-demo/gateway.log`) also records each A2A call
with `protocol=a2a`, `a2a.method`, `a2a.task.state` and the calling agent. `./demo-a2a.sh --log`
shows them as a table. A raw entry looks like this:

```text
http.path=/agents/researcher http.status=200 protocol=a2a a2a.method=message/send
a2a.result.kind=task a2a.task.state=completed agentgateway.user="coordinator-agent"
```

`./verify.sh` also checks the A2A route (401 without a key, and the card rewrite when the researcher is running).

## Day-to-day

| Task | Command |
| --- | --- |
| Start (env key) | `./run.sh` |
| Start (key in UI) | `./run.sh --ui` |
| Copy the virtual key | `./run.sh --copy-key` |
| Check | `./verify.sh [model]` |
| Agent-to-agent demo | `./demo-a2a.sh ["question"]` |
| Same, researcher on fixed steps | `./demo-a2a.sh --scripted ["question"]` |
| Recent A2A calls | `./demo-a2a.sh --log [N]` |
| Stop | Ctrl-C in the `run.sh` terminal |
| Rotate the virtual key | `rm ~/.config/agentgateway-demo/secrets/virtual-key`, then restart |
| See your UI edits | `diff config.yaml ~/.local/state/agentgateway-demo/config.yaml` |
| Drop your UI edits | `./run.sh --reset-config` (add `--ui` in UI mode) |
| Wipe everything local | `./run.sh --reset` |

`run.sh` honors `AGW_CONFIG_DIR` and `AGW_STATE_DIR` if you want the secrets or data somewhere else.

## Files

| File | Purpose |
| --- | --- |
| [config.yaml](config.yaml) | Env-var mode: provider key from `$ANTHROPIC_API_KEY`. The template for the working config |
| [config.ui.yaml](config.ui.yaml) | UI mode: same policies, no models. The template for the UI-mode working config |
| [run.sh](run.sh) | Generates local keys, sets variables, validates, starts |
| [verify.sh](verify.sh) | End-to-end checks against the running gateway |
| [demo-a2a.sh](demo-a2a.sh) | Starts the researcher agent and runs the coordinator |
| [docs/a2a-walkthrough.md](docs/a2a-walkthrough.md) | Step-by-step A2A demo with screenshots and diagrams |
| [docs/demo-script.md](docs/demo-script.md) | Presenter's script for the A2A demo: what to show and say |
| [agents/](agents/) | The two A2A demo agents and a tiny LLM/MCP/A2A client (`gateway.py`) |
| [.githooks/pre-commit](.githooks/pre-commit) | Blocks commits that look like they contain keys |

## Known limits

- The metrics (`:15020`) and readiness (`:15021`) ports listen on all interfaces (agentgateway
  defaults). They expose no secrets, but you can block them with the macOS firewall.
- The admin UI has no login, and it can change the gateway's whole config. It is safe only
  because it listens on loopback: anything running on this Mac can reach it.
- In UI mode the Anthropic key is stored in the working config
  (`~/.local/state/agentgateway-demo/config.ui.yaml`, mode 600). `./run.sh --reset` deletes it.
- UI edits stay in the working copy; they never flow back to the repo on their own.
- Guardrails are simple regex detectors: a seatbelt, not data loss prevention. They also misfire:
  the built-in phone pattern matches dates like `2024-01-01`, which appear in docs examples,
  so phone numbers are masked rather than rejected. Otherwise the autonomous researcher fails
  whenever it reads such a page.
- The researcher listens on `127.0.0.1:9101`. Another local process could call it directly and
  skip the gateway; the demo relies on loopback only, not on a gateway-only credential.
- The MCP mask only covers email addresses in the two docs tools' inputs. Model calls are
  covered by the broader LLM guardrails.
- The gateway watches the working copy, not the repo file. After editing the repo's config,
  restart `run.sh` to pick it up. A new `${VARIABLE}` also needs `run.sh` to set it; until then
  the gateway keeps its last good config and logs `environment variable not found`.
