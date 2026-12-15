"""Tiny clients for the three kinds of traffic agentgateway carries in this demo:
LLM (Anthropic Messages API), MCP (streamable HTTP) and A2A (JSON-RPC, v0.3).

Standard library only (Python 3.9+), so the demo needs nothing installed.
Every call goes to the gateway with the calling agent's own virtual key.
"""
import json
import os
import urllib.error
import urllib.request
import uuid

GATEWAY = os.environ.get("AGW_GATEWAY_URL", "http://127.0.0.1:4000")
SECRETS_DIR = os.path.join(
    os.environ.get("AGW_CONFIG_DIR", os.path.expanduser("~/.config/agentgateway-demo")), "secrets"
)


class GatewayError(Exception):
    """A non-success answer from the gateway (or from what it proxies)."""

    def __init__(self, status, detail):
        super().__init__("HTTP %s: %s" % (status, detail))
        self.status = status
        self.detail = detail


def load_key(agent):
    """Read an agent's virtual key from the secrets folder that run.sh manages."""
    with open(os.path.join(SECRETS_DIR, "%s-key" % agent)) as f:
        return f.read().strip()


def _request(method, url, key, payload=None, headers=None, timeout=120):
    h = {"accept": "application/json"}
    if key:
        h["authorization"] = "Bearer " + key
    data = None
    if payload is not None:
        data = json.dumps(payload).encode()
        h["content-type"] = "application/json"
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read()


def _detail(body):
    return body.decode("utf-8", "replace").strip()[:300]


# --- LLM ---------------------------------------------------------------------

def ask_claude(key, model, system, prompt, max_tokens=4000):
    """One Messages API call through the gateway. Returns the reply text.

    Leave max_tokens generous: newer models may think before answering, and thinking
    tokens count against the same limit.
    """
    status, _, body = _request(
        "POST",
        GATEWAY + "/v1/messages",
        key,
        {
            "model": model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": prompt}],
        },
    )
    if status != 200:
        raise GatewayError(status, _detail(body))
    reply = json.loads(body)
    text = "".join(b.get("text", "") for b in reply.get("content", []) if b.get("type") == "text")
    if not text.strip():
        raise GatewayError(status, "model returned no text (stop_reason=%s)" % reply.get("stop_reason"))
    return text


def claude_turn(key, model, system, messages, tools=None, tool_choice=None, max_tokens=4000):
    """One Messages API turn with tools, through the gateway. Returns the whole reply,
    so the caller can run any tool_use blocks and continue the conversation."""
    payload = {"model": model, "max_tokens": max_tokens, "system": system, "messages": messages}
    if tools:
        payload["tools"] = tools
    if tool_choice:
        payload["tool_choice"] = tool_choice
    status, _, body = _request("POST", GATEWAY + "/v1/messages", key, payload)
    if status != 200:
        raise GatewayError(status, _detail(body))
    return json.loads(body)


# --- MCP ---------------------------------------------------------------------

class McpClient:
    """Minimal streamable-HTTP MCP client: initialize, list and call tools."""

    def __init__(self, key, url=None):
        self.key = key
        self.url = url or GATEWAY + "/mcp"
        self.session = None
        self.next_id = 0

    def _rpc(self, method, params=None, notify=False):
        payload = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            payload["params"] = params
        if not notify:
            self.next_id += 1
            payload["id"] = self.next_id
        headers = {"accept": "application/json, text/event-stream"}
        if self.session:
            headers["mcp-session-id"] = self.session
        status, h, body = _request("POST", self.url, self.key, payload, headers)
        self.session = h.get("mcp-session-id", self.session)
        if status >= 400:
            raise GatewayError(status, _detail(body))
        if notify:
            return None
        text = body.decode("utf-8", "replace")
        if "text/event-stream" in h.get("content-type", ""):
            messages = [
                json.loads(line[5:]) for line in text.splitlines()
                if line.startswith("data:") and line[5:].strip()
            ]
            msg = next(m for m in messages if m.get("id") == payload["id"])
        else:
            msg = json.loads(text)
        if msg.get("error"):
            raise GatewayError(status, json.dumps(msg["error"]))
        return msg["result"]

    def connect(self):
        self._rpc("initialize", {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "agentgateway-demo-agent", "version": "0.1.0"},
        })
        self._rpc("notifications/initialized", notify=True)
        return self

    def list_tools(self):
        return [t["name"] for t in self._rpc("tools/list")["tools"]]

    def tool_defs(self):
        """The tools the gateway offers, as Anthropic tool definitions. The gateway only
        lists the tools its mcpAuthorization rule allows, so the model can't see others."""
        return [
            {"name": t["name"], "description": t.get("description", ""), "input_schema": t["inputSchema"]}
            for t in self._rpc("tools/list")["tools"]
        ]

    def call_tool(self, name, arguments):
        result = self._rpc("tools/call", {"name": name, "arguments": arguments})
        text = "\n".join(c.get("text", "") for c in result.get("content", []) if c.get("type") == "text")
        if result.get("isError"):
            raise GatewayError(200, "tool error: " + text[:300])
        return text


# --- A2A ---------------------------------------------------------------------

def a2a_agent_card(key, agent_base_url):
    """Fetch an agent's card (A2A v0.3: /.well-known/agent-card.json)."""
    status, _, body = _request("GET", agent_base_url.rstrip("/") + "/.well-known/agent-card.json", key)
    if status != 200:
        raise GatewayError(status, _detail(body))
    return json.loads(body)


def a2a_send(key, agent_url, text, timeout=180):
    """Send one text message (JSON-RPC message/send) and return the result (a Task)."""
    status, _, body = _request(
        "POST",
        agent_url,
        key,
        {
            "jsonrpc": "2.0",
            "id": str(uuid.uuid4()),
            "method": "message/send",
            "params": {
                "message": {
                    "kind": "message",
                    "role": "user",
                    "messageId": str(uuid.uuid4()),
                    "parts": [{"kind": "text", "text": text}],
                }
            },
        },
        timeout=timeout,
    )
    if status != 200:
        raise GatewayError(status, _detail(body))
    reply = json.loads(body)
    if reply.get("error"):
        raise GatewayError(status, json.dumps(reply["error"]))
    return reply["result"]


def task_text(task):
    """Join the text parts of a Task's artifacts, or of its status message."""
    parts = [p for a in task.get("artifacts", []) for p in a.get("parts", [])]
    if not parts:
        parts = (task.get("status", {}).get("message") or {}).get("parts", [])
    return "\n".join(p.get("text", "") for p in parts if p.get("kind") == "text")
