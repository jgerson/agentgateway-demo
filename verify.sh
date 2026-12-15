#!/usr/bin/env bash
# Check a running gateway started with ./run.sh. Sends one small model request
# (a few tokens of real usage) and one MCP search.
set -uo pipefail

KEY_FILE="${AGW_CONFIG_DIR:-$HOME/.config/agentgateway-demo}/secrets/virtual-key"
BASE="http://127.0.0.1:4000"
MODEL="${1:-claude-haiku-5-5}"
[[ -s "$KEY_FILE" ]] || { echo "no virtual key; start ./run.sh first" >&2; exit 1; }
AUTH="Authorization: Bearer $(tr -d '\n' < "$KEY_FILE")"
fail=0
check() { # name expected actual
  if [[ "$2" == "$3" ]]; then echo "PASS  $1 ($3)"; else echo "FAIL  $1 (expected $2, got $3)"; fail=1; fi
}

body="{\"model\":\"$MODEL\",\"max_tokens\":20,\"messages\":[{\"role\":\"user\",\"content\":\"Reply with exactly: gateway ok\"}]}"
check "LLM without key is rejected" 401 \
  "$(curl -s -o /dev/null -w '%{http_code}' -m 30 "$BASE/v1/messages" -H 'content-type: application/json' -d "$body")"
check "LLM with virtual key ($MODEL)" 200 \
  "$(curl -s -o /dev/null -w '%{http_code}' -m 60 "$BASE/v1/messages" -H 'content-type: application/json' -H "$AUTH" -d "$body")"
pii="{\"model\":\"$MODEL\",\"max_tokens\":5,\"messages\":[{\"role\":\"user\",\"content\":\"mail test@example.invalid\"}]}"
check "PII guardrail blocks a prompt with an email" 403 \
  "$(curl -s -o /dev/null -w '%{http_code}' -m 30 "$BASE/v1/messages" -H 'content-type: application/json' -H "$AUTH" -d "$pii")"

init='{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"verify","version":"0"}}}'
mcp=(-s -m 30 "$BASE/mcp" -H 'content-type: application/json' -H 'accept: application/json, text/event-stream')
check "MCP without key is rejected" 401 "$(curl "${mcp[@]}" -o /dev/null -w '%{http_code}' -d "$init")"
session="$(curl "${mcp[@]}" -H "$AUTH" -D - -o /dev/null -d "$init" | tr -d '\r' | awk -F': ' 'tolower($1)=="mcp-session-id"{print $2}')"
[[ -n "$session" ]] && check "MCP initialize with key" ok ok || check "MCP initialize with key" session-id none
curl "${mcp[@]}" -H "$AUTH" -H "mcp-session-id: $session" -o /dev/null -d '{"jsonrpc":"2.0","method":"notifications/initialized"}'
tools="$(curl "${mcp[@]}" -H "$AUTH" -H "mcp-session-id: $session" -d '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' \
  | sed -n 's/^data: //p' | grep -oE '"name":"[a-z_]+"' | sort | tr '\n' ' ')"
check "MCP tools limited to read-only" '"name":"query_docs_filesystem_vantage" "name":"search_vantage" ' "$tools"

card="$BASE/agents/researcher/.well-known/agent-card.json"
check "A2A without key is rejected" 401 "$(curl -s -o /dev/null -w '%{http_code}' -m 10 "$card")"
if curl -s -o /dev/null -m 2 "http://127.0.0.1:${RESEARCHER_PORT:-9101}/agents/researcher/.well-known/agent-card.json"; then
  url="$(curl -s -m 10 "$card" -H "$AUTH" | grep -oE '"url":"[^"]+"')"
  check "A2A agent card URL rewritten to the gateway" "\"url\":\"$BASE/agents/researcher\"" "$url"
else
  echo "SKIP  A2A agent card (researcher not running; ./demo-a2a.sh starts it)"
fi

exit $fail
