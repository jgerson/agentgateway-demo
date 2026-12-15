"""Docs Researcher: a small A2A agent (JSON-RPC, A2A v0.3).

It answers questions about the public Vantage docs. For each request it:
  1. searches the docs with the MCP tool search_vantage  (through the gateway)
  2. writes an answer from those excerpts with Claude Haiku (through the gateway)

It listens on 127.0.0.1:9101 and is meant to be reached through agentgateway at
http://127.0.0.1:4000/agents/researcher (see the `routes` section of config.yaml).
It uses its own virtual key (researcher-key) for its LLM and MCP calls.

Run:  python3 agents/researcher.py
"""
import datetime
import json
import os
import re
import sys
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gateway import GatewayError, McpClient, ask_claude, load_key  # noqa: E402

HOST, PORT = "127.0.0.1", int(os.environ.get("RESEARCHER_PORT", "9101"))
BASE_PATH = "/agents/researcher"
MODEL = os.environ.get("RESEARCHER_MODEL", "claude-haiku-5-5")
KEY = load_key("researcher")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

AGENT_CARD = {
    "protocolVersion": "0.3.0",
    "name": "Docs Researcher",
    "description": "Searches the public Vantage documentation and answers with cited links.",
    # agentgateway rewrites this URL to its own address when the card is fetched through it.
    "url": "http://%s:%d%s" % (HOST, PORT, BASE_PATH),
    "preferredTransport": "JSONRPC",
    "version": "0.1.0",
    "capabilities": {"streaming": False, "pushNotifications": False},
    "defaultInputModes": ["text/plain"],
    "defaultOutputModes": ["text/plain"],
    "skills": [{
        "id": "docs-research",
        "name": "Docs research",
        "description": "Find and summarize what the Vantage docs say about a topic, with links.",
        "tags": ["docs", "research", "mcp"],
        "examples": ["How do I connect the Vantage MCP server to Claude?"],
    }],
}

SYSTEM = (
    "You are a documentation researcher. Answer only from the documentation excerpts "
    "provided. Be concise: at most 8 bullet points or short steps. After each fact, cite "
    "the doc link it came from in parentheses. If the excerpts don't answer the question, say so."
)


def log(msg):
    print("[researcher] " + msg, flush=True)


def research(question):
    log("MCP  search_vantage via gateway: %r" % question[:80])
    if EMAIL.search(question):
        # This log shows the query as the agent sends it. The gateway's mcpGuardrails
        # (config.yaml) replace the address with [EMAIL] before it reaches the docs server.
        log("     note: the gateway masks the email as [EMAIL] before the search leaves")
    docs = McpClient(KEY).connect().call_tool("search_vantage", {"query": question})
    log("LLM  %s via gateway (%d chars of excerpts)" % (MODEL, len(docs)))
    prompt = "Question: %s\n\nDocumentation excerpts:\n%s" % (question, docs[:12000])
    return ask_claude(KEY, MODEL, SYSTEM, prompt)


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def make_task(context_id, request_message, state, text):
    task_id = str(uuid.uuid4())
    reply = {
        "kind": "message", "role": "agent", "messageId": str(uuid.uuid4()),
        "parts": [{"kind": "text", "text": text}], "taskId": task_id, "contextId": context_id,
    }
    task = {
        "kind": "task", "id": task_id, "contextId": context_id,
        "status": {"state": state, "timestamp": now()},
        "history": [request_message],
    }
    if state == "completed":
        task["artifacts"] = [{
            "artifactId": str(uuid.uuid4()), "name": "answer",
            "parts": [{"kind": "text", "text": text}],
        }]
    else:
        task["status"]["message"] = reply
    return task


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep stdout for the demo trace
        pass

    def _send(self, status, payload):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.split("?")[0] in (BASE_PATH + "/.well-known/agent-card.json",
                                       BASE_PATH + "/.well-known/agent.json"):
            log("A2A  agent card requested")
            self._send(200, AGENT_CARD)
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path.split("?")[0].rstrip("/") != BASE_PATH:
            return self._send(404, {"error": "not found"})
        try:
            req = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))))
        except ValueError:
            return self._send(200, {"jsonrpc": "2.0", "id": None,
                                    "error": {"code": -32700, "message": "Parse error"}})
        rpc_id, method = req.get("id"), req.get("method")
        if method != "message/send":
            return self._send(200, {"jsonrpc": "2.0", "id": rpc_id,
                                    "error": {"code": -32601, "message": "Method not found: %s" % method}})
        message = (req.get("params") or {}).get("message") or {}
        question = "\n".join(p.get("text", "") for p in message.get("parts", []) if p.get("kind") == "text").strip()
        context_id = message.get("contextId") or str(uuid.uuid4())
        log("A2A  message/send received: %r" % question[:80])
        if not question:
            task = make_task(context_id, message, "rejected", "Send the question as a text part.")
        else:
            try:
                task = make_task(context_id, message, "completed", research(question))
            except GatewayError as e:
                log("FAIL gateway answered %s" % e.status)
                task = make_task(context_id, message, "failed", "The gateway rejected a call: %s" % e)
        log("A2A  task %s" % task["status"]["state"])
        self._send(200, {"jsonrpc": "2.0", "id": rpc_id, "result": task})


if __name__ == "__main__":
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    log("listening on http://%s:%d%s (reach it through the gateway at /agents/researcher)" % (HOST, PORT, BASE_PATH))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
