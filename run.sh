#!/usr/bin/env bash
# Start a local agentgateway (OSS, standalone, native binary) from this repo.
#
#   ./run.sh              provider key from $ANTHROPIC_API_KEY (prompts, hidden, if unset)
#   ./run.sh --ui         enter the provider key in the UI instead
#   ./run.sh --reset-config   start again from the repo's config, dropping UI edits
#                             (combine with --ui for UI mode)
#   ./run.sh --copy-key   copy the local virtual key to the clipboard (macOS)
#   ./run.sh --reset      delete local secrets and data (keeps the repo)
#
# The gateway runs on a working copy of config.yaml (or config.ui.yaml) in $AGW_STATE_DIR.
# Everything is editable in the UI, which saves changes to that copy, never to the repo.
#
# Secrets and data live outside the repo:
#   $AGW_CONFIG_DIR (default ~/.config/agentgateway-demo)       virtual key, session key
#   $AGW_STATE_DIR  (default ~/.local/state/agentgateway-demo)  working config, analytics DB, logs
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AGW_CONFIG_DIR="${AGW_CONFIG_DIR:-$HOME/.config/agentgateway-demo}"
AGW_STATE_DIR="${AGW_STATE_DIR:-$HOME/.local/state/agentgateway-demo}"
SECRETS_DIR="$AGW_CONFIG_DIR/secrets"
VIRTUAL_KEY_FILE="$SECRETS_DIR/virtual-key"
SESSION_KEY_FILE="$SECRETS_DIR/session-key"

die() { echo "run.sh: $*" >&2; exit 1; }

MODE=env
RESET_CONFIG=0
for arg in "$@"; do
case "$arg" in
  --ui ) MODE=ui ;;
  --reset-config ) RESET_CONFIG=1 ;;
  --copy-key )
    [[ -s "$VIRTUAL_KEY_FILE" ]] || die "no virtual key yet; run ./run.sh first"
    command -v pbcopy >/dev/null || die "pbcopy not found; the key is in $VIRTUAL_KEY_FILE"
    tr -d '\n' < "$VIRTUAL_KEY_FILE" | pbcopy
    echo "Virtual key copied to the clipboard."
    exit 0 ;;
  --reset )
    echo "This deletes $AGW_CONFIG_DIR and $AGW_STATE_DIR (virtual key, session key, analytics, UI edits)."
    read -r -p "Type 'reset' to continue: " answer
    [[ "$answer" == reset ]] || die "cancelled"
    rm -rf "$AGW_CONFIG_DIR" "$AGW_STATE_DIR"
    echo "Local secrets and data removed. Revoke any provider key you no longer use at console.anthropic.com."
    exit 0 ;;
  -h|--help ) sed -n '2,16p' "$0"; exit 0 ;;
  * ) die "unknown option: $arg (see ./run.sh --help)" ;;
esac
done

command -v agentgateway >/dev/null || die "agentgateway not found on PATH; see https://agentgateway.dev/docs/standalone/latest/documentation/setup/install/binary/"

# Private directories for secrets and data.
umask 077
mkdir -p "$SECRETS_DIR" "$AGW_STATE_DIR"
chmod 700 "$AGW_CONFIG_DIR" "$SECRETS_DIR" "$AGW_STATE_DIR"

# First run: generate the local virtual key and the MCP session key.
if [[ ! -s "$VIRTUAL_KEY_FILE" ]]; then
  printf 'vk-demo-%s' "$(openssl rand -hex 24)" > "$VIRTUAL_KEY_FILE"
  echo "Created a virtual key in $VIRTUAL_KEY_FILE (use ./run.sh --copy-key)."
fi
if [[ ! -s "$SESSION_KEY_FILE" ]]; then
  openssl rand -hex 32 > "$SESSION_KEY_FILE"
fi
# Each demo agent (agents/) gets its own key, so logs and costs show which agent did what.
for agent in coordinator researcher; do
  if [[ ! -s "$SECRETS_DIR/$agent-key" ]]; then
    printf 'vk-%s-%s' "$agent" "$(openssl rand -hex 24)" > "$SECRETS_DIR/$agent-key"
  fi
done

key_hash() { echo "sha256:$(shasum -a 256 "$1" | cut -d' ' -f1)"; }
export AGW_STATE_DIR
export AGW_VIRTUAL_KEY_HASH="$(key_hash "$VIRTUAL_KEY_FILE")"
export AGW_COORDINATOR_KEY_HASH="$(key_hash "$SECRETS_DIR/coordinator-key")"
export AGW_RESEARCHER_KEY_HASH="$(key_hash "$SECRETS_DIR/researcher-key")"
export SESSION_KEY="$(tr -d '\n' < "$SESSION_KEY_FILE")"

if [[ "$MODE" == env ]]; then
  if [[ -z "${ANTHROPIC_API_KEY:-}" ]]; then
    read -r -s -p "Anthropic API key (hidden; leave empty to enter it in the UI instead): " ANTHROPIC_API_KEY
    echo
    if [[ -z "$ANTHROPIC_API_KEY" ]]; then
      MODE=ui
    fi
  fi
  [[ "$MODE" == env ]] && export ANTHROPIC_API_KEY
fi
if [[ "$MODE" == ui ]]; then
  unset ANTHROPIC_API_KEY
  SOURCE="$REPO_DIR/config.ui.yaml"
else
  SOURCE="$REPO_DIR/config.yaml"
fi

# Working copy: the UI edits this file (storage mode `file`), so the repo stays a clean
# template and a key typed into the UI never lands in git. We remember which repo version
# it came from, to pick up repo changes when there are no UI edits to lose.
CONFIG="$AGW_STATE_DIR/$(basename "$SOURCE")"
STAMP="$CONFIG.origin"
sha() { shasum -a 256 "$1" | cut -d' ' -f1; }
fresh_copy() {
  cp "$SOURCE" "$CONFIG" && chmod 600 "$CONFIG"
  echo "$(sha "$SOURCE") $(sha "$CONFIG")" > "$STAMP"
}
if [[ ! -f "$CONFIG" || ! -f "$STAMP" || $RESET_CONFIG == 1 ]]; then
  fresh_copy
  echo "Working config: $CONFIG (fresh copy of $(basename "$SOURCE"))"
else
  read -r source_was copy_was < "$STAMP"
  if [[ "$(sha "$SOURCE")" != "$source_was" ]]; then
    if [[ "$(sha "$CONFIG")" == "$copy_was" ]]; then
      fresh_copy
      echo "Working config: updated from the repo's $(basename "$SOURCE")"
    else
      echo "Note: the repo's $(basename "$SOURCE") changed, but the working config has UI edits,"
      echo "      so it is kept. See the differences:  diff $(basename "$SOURCE") $CONFIG"
      echo "      Start again from the repo's version (drops UI edits):  ./run.sh$([[ $MODE == ui ]] && echo ' --ui') --reset-config"
    fi
  fi
fi

agentgateway --validate-only -f "$CONFIG" >/dev/null || die "configuration is invalid: $CONFIG (start again from the repo with --reset-config)"

cat <<EOF

agentgateway ($MODE mode, $(basename "$CONFIG"))
  LLM API   http://127.0.0.1:4000/v1/messages and /v1/chat/completions
  MCP       http://127.0.0.1:4000/mcp
  A2A       http://127.0.0.1:4000/agents/researcher   (start it with ./demo-a2a.sh)
  UI        http://localhost:15000/ui   (editable; changes go to the working config)
  Config    $CONFIG
  Auth      Authorization: Bearer <virtual key>   (./run.sh --copy-key)
EOF
[[ "$MODE" == ui ]] && echo "  Next      add the Claude models and your provider key in the UI: LLM > Models"
echo "  Log       $AGW_STATE_DIR/gateway.log      Stop with Ctrl-C"
echo

agentgateway -f "$CONFIG" 2>&1 | tee -a "$AGW_STATE_DIR/gateway.log"
