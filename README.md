# agentgateway-demo

A personal hobby project: a small, repeatable local setup of the open-source
[agentgateway](https://agentgateway.dev) in front of the Claude API and a public
docs MCP server. Delete it and bring it back at any time with one command.

**Target:** OSS agentgateway · standalone configuration · native binary · tested with v1.8.1 on macOS (Apple silicon).
Docs: <https://agentgateway.dev/docs/standalone/latest/>

Not affiliated with agentgateway, Anthropic or Vantage. Nothing here is production-hardened.

## What you get

```text
  your tools ──Bearer <virtual key>──▶ 127.0.0.1:4000 ─┬─▶ /v1/messages, /v1/chat/completions ──▶ Anthropic API
  (curl, SDKs, Claude Code,                            │     models: claude-haiku-5-5, claude-sonnet-5-5
   containers)                                         │     PII guardrails on prompts and replies
                                                       └─▶ /mcp ──▶ https://docs.vantage.sh/mcp
                                                             only 2 read-only tools allowed
  you (browser) ──▶ localhost:15000/ui   admin UI, analytics, logs (loopback only)
```

| Feature | How |
| --- | --- |
| Two Claude models | `llm.models` in [config.yaml](config.yaml) |
| One virtual key for every client | `llm.policies.apiKey` and `mcp.policies.apiKey`, `mode: strict`; only the SHA-256 hash is in config |
| Read-only docs MCP | `mcpAuthorization` allows `search_vantage` and `query_docs_filesystem_vantage`, nothing else |
| PII guardrails | built-in regex detectors (email, phone, card, SSN, SIN) reject the request or reply |
| Analytics and logs with cost | SQLite database outside the repo; metadata only, prompts are not stored |
| Local only | gateway on `127.0.0.1:4000`, UI on `localhost:15000` |

## No secrets in this repo

Everything secret or generated lives **outside** the repo:

| What | Where | Created by |
| --- | --- | --- |
| Anthropic API key | your shell (`ANTHROPIC_API_KEY`), or the UI database in `--ui` mode | you |
| Virtual key (raw) | `~/.config/agentgateway-demo/secrets/virtual-key` (mode 600) | `run.sh`, first run |
| Session key for MCP | `~/.config/agentgateway-demo/secrets/session-key` (mode 600) | `run.sh`, first run |
| Analytics DB, gateway log | `~/.local/state/agentgateway-demo/` (mode 700) | agentgateway |

The configs only reference variables (`$ANTHROPIC_API_KEY`, `${AGW_VIRTUAL_KEY_HASH}`,
`${AGW_STATE_DIR}`), which `run.sh` sets at start-up. The UI runs read-only in env mode, so
it can't write a key back into the file. `.gitignore` and a pre-commit hook in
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

**Option A: environment variable** (config fully in git, UI read-only)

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

UI mode uses `hybrid` storage. Your models are saved in
`~/.local/state/agentgateway-demo/data.db` and survive restarts, and the repo files are
never changed. Everything else (virtual key, guardrails, MCP) still comes from
[config.ui.yaml](config.ui.yaml) and can't be overridden from the UI.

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

## Day-to-day

| Task | Command |
| --- | --- |
| Start (env key) | `./run.sh` |
| Start (key in UI) | `./run.sh --ui` |
| Copy the virtual key | `./run.sh --copy-key` |
| Check | `./verify.sh [model]` |
| Stop | Ctrl-C in the `run.sh` terminal |
| Rotate the virtual key | `rm ~/.config/agentgateway-demo/secrets/virtual-key`, then restart |
| Wipe everything local | `./run.sh --reset` |

`run.sh` honors `AGW_CONFIG_DIR` and `AGW_STATE_DIR` if you want the secrets or data somewhere else.

## Files

| File | Purpose |
| --- | --- |
| [config.yaml](config.yaml) | Env-var mode: provider key from `$ANTHROPIC_API_KEY`, UI read-only |
| [config.ui.yaml](config.ui.yaml) | UI mode: same policies, no models; hybrid storage |
| [run.sh](run.sh) | Generates local keys, sets variables, validates, starts |
| [verify.sh](verify.sh) | End-to-end checks against the running gateway |
| [.githooks/pre-commit](.githooks/pre-commit) | Blocks commits that look like they contain keys |

## Known limits

- The metrics (`:15020`) and readiness (`:15021`) ports listen on all interfaces (agentgateway
  defaults). They expose no secrets, but you can block them with the macOS firewall.
- The admin UI has no login. It is safe only because it listens on loopback.
- In UI mode the Anthropic key is stored in the local SQLite database
  (`~/.local/state/agentgateway-demo/`, mode 700). `./run.sh --reset` deletes it.
- Guardrails are simple regex detectors: a seatbelt, not data loss prevention.
