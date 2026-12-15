#!/usr/bin/env bash
# Agent-to-agent demo. Start the gateway first (./run.sh), then in another terminal:
#
#   ./demo-a2a.sh                         ask the default question
#   ./demo-a2a.sh "your question"         ask your own question
#   ./demo-a2a.sh --as researcher "..."   use the wrong agent's key for the A2A call (401)
#   ./demo-a2a.sh --no-key "..."          call the researcher with no key (401)
#   ./demo-a2a.sh --direct "..."          skip planning; forward the question to the researcher as-is
#                                         (try it with an email address: the researcher's LLM call is blocked)
#   ./demo-a2a.sh --scripted "..."        the researcher follows fixed steps (one search, one summary)
#                                         instead of choosing its own; combine with any option above
#   ./demo-a2a.sh --log [N]               show the last N calls on the A2A route from the gateway log
#
# Starts the Docs Researcher agent in the background for the run, then runs the
# coordinator. The researcher's output goes to $AGW_STATE_DIR/researcher.log.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STATE_DIR="${AGW_STATE_DIR:-$HOME/.local/state/agentgateway-demo}"
PORT="${RESEARCHER_PORT:-9101}"

command -v python3 >/dev/null || { echo "demo-a2a.sh: python3 not found" >&2; exit 1; }

# --log [N]: show the last N calls on the A2A route, as the gateway logged them.
if [[ "${1:-}" == "--log" ]]; then
  grep 'route=default/researcher-agent' "$STATE_DIR/gateway.log" | tail -n "${2:-8}" | python3 -c '
import re, sys
print("%-8s %-5s %-47s %-6s %-13s %-10s %s" % ("TIME", "VERB", "PATH", "STATUS", "A2A METHOD", "TASK", "CALLER"))
for line in sys.stdin:
    f = {k: v.strip("\"") for k, v in re.findall(r"([\w.]+)=(\"[^\"]*\"|\S+)", line)}
    print("%-8s %-5s %-47s %-6s %-13s %-10s %s" % (
        line[11:19], f.get("http.method", ""), f.get("http.path", ""), f.get("http.status", ""),
        f.get("a2a.method", "-"), f.get("a2a.task.state", "-"), f.get("agentgateway.user", "(not authenticated)")))
'
  exit 0
fi
# --scripted is for the researcher; everything else goes to the coordinator.
mode=autonomous
args=()
for a in "$@"; do
  if [[ "$a" == "--scripted" ]]; then mode=scripted; else args+=("$a"); fi
done

curl -s -o /dev/null -m 3 http://127.0.0.1:4000/ \
  || { echo "demo-a2a.sh: the gateway is not running; start ./run.sh first" >&2; exit 1; }
[[ -s "${AGW_CONFIG_DIR:-$HOME/.config/agentgateway-demo}/secrets/researcher-key" ]] \
  || { echo "demo-a2a.sh: no agent keys yet; restart ./run.sh once to create them" >&2; exit 1; }

started_here=0
if ! curl -s -o /dev/null -m 2 "http://127.0.0.1:$PORT/agents/researcher/.well-known/agent-card.json"; then
  RESEARCHER_MODE=$mode python3 "$REPO_DIR/agents/researcher.py" >>"$STATE_DIR/researcher.log" 2>&1 &
  researcher_pid=$!
  started_here=1
  trap 'kill "$researcher_pid" 2>/dev/null || true' EXIT
  for _ in $(seq 1 30); do
    curl -s -o /dev/null -m 1 "http://127.0.0.1:$PORT/agents/researcher/.well-known/agent-card.json" && break
    sleep 0.2
  done
fi

if [[ $started_here == 1 ]]; then
  echo "[demo] researcher started in $mode mode"
else
  echo "[demo] researcher already running on :$PORT, in the mode it was started with"
fi
log_start=$(wc -l <"$STATE_DIR/researcher.log" 2>/dev/null || echo 0)
status=0
python3 "$REPO_DIR/agents/coordinator.py" ${args[@]+"${args[@]}"} || status=$?

if [[ -f "$STATE_DIR/researcher.log" ]]; then
  echo
  echo "--- researcher agent, this run ---"
  this_run="$(tail -n +"$((log_start + 1))" "$STATE_DIR/researcher.log")"
  echo "${this_run:-(nothing: no request reached the researcher)}"
fi
[[ $started_here == 1 ]] || echo "(researcher was already running on :$PORT)"
exit $status
