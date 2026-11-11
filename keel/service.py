"""Module 0x09 — the final service: everything you built, wired into one deployable app.

    browser (keel/settings.html) --> Service.handle --> API key (0x05) --> rate limit (0x05)
        PUT  /api/settings  --> UserModels.save (0x07)                       the user picks their model
        POST /api/chat      --> Assistant.ask:  RAG (0x04) + agent with tools (0x03) on THE USER'S model (0x07)
        GET  /metrics       --> Metrics (0x06)          and one log line per request (0x06)

Run it for real:  python -m keel      (see keel/__main__.py for the environment variables)

Write your code ONLY where it says  # YOUR CODE HERE  (delete the `raise` line below it).
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

import platform_kit as P
from keel.agent import Tool, run_agent
from keel.byom import SettingsError, split_thinking
from keel.observability import log_line
from keel.rag import SYSTEM, build_context
from keel.types import LLMError, Message

PAGE = (Path(__file__).parent / "settings.html").read_bytes()
ROUTES = {"/": {"GET"}, "/healthz": {"GET"}, "/metrics": {"GET"}, "/api/settings": {"GET", "PUT"},
          "/api/chat": {"POST"}}


def order_tool(backends, tenant):
    """Given: the agent's tool, bound to ONE customer: it can only ever read that customer's orders."""
    return Tool("get_order_status", P.TOOL_DESCRIPTIONS["get_order_status"], P.TOOL_SCHEMAS["get_order_status"],
                lambda order_id: backends.order_status(tenant, order_id))


# =====================================================================================================
# TASK 1 — the assistant: RAG + tools, on the model the user chose
#
# Assistant(models, index, backends, tenants)       tenants: {user: tenant}, e.g. {"alice": "acme"}
# ask(user, question) -> {"answer", "sources", "provider", "model"}
#   1. gateway, alias = models.gateway_for(user)                  (LookupError if no model chosen: let it propagate)
#   2. tenant = tenants[user];  docs = index.search(question, tenant);  context = build_context(docs, 1500)
#   3. tools = {"get_order_status": order_tool(backends, tenant)}
#   4. text, _ = run_agent(gateway, alias, [Message("user", f"{context}\n\nQuestion: {question}")], tools, system=SYSTEM)
#   5. answer = split_thinking(text)[0]
#      sources = the [doc:ID] ids in the answer that are in docs (like rag.answer)
#      provider, model = the user's choice (models.view(user))
# =====================================================================================================

class Assistant:
    def __init__(self, models, index, backends, tenants):
        self.models, self.index, self.backends, self.tenants = models, index, backends, dict(tenants)

    def ask(self, user, question): 
        gateway, alias = self.models.gateway_for(user)
        tenant = self.tenants[user]
        docs = self.index.search(question, tenant)
        context = build_context(docs, 1500)
        tools = {"get_order_status": order_tool(self.backends, tenant)}
        text, _ = run_agent(gateway, alias, [Message("user", f"{context}\n\nQuestion: {question}")], tools, system=SYSTEM)
        answer = split_thinking(text)[0]
        given = [d.id for d in docs]
        sources = [i for i in re.findall(f"\[doc:([^\]]+)\]", answer.text) if i in given]
        provider, model = self.models.view(user)
        return {"answer": answer,
                "sources": sources,
                "provider": provider,
                "model": model}



# =====================================================================================================
# TASK 2 — the HTTP service
#
# Service(assistant, models, keys, limiter, metrics, log=print).handle(method, path, headers, body) -> (status, headers, body)
#   GET  /            -> 200, content-type "text/html; charset=utf-8", PAGE              (no key needed)
#   GET  /healthz     -> 200 {"status": "ok"}                                            (no key needed)
#   GET  /metrics     -> 200, content-type "text/plain", metrics.render()                (no key needed)
#   every /api/ path needs "authorization: Bearer <api key>" -> keys.user_for(...); missing/unknown -> 401
#   GET  /api/settings  -> 200 models.view(user), or 404 {"error": "no model chosen yet"}
#   PUT  /api/settings  -> 200 models.save(user, body) | 400 {"errors": SettingsError.errors} | bad JSON -> 400
#   POST /api/chat      body {"message": "..."}:  limiter.allow(user) False -> 429
#                       message not a non-empty string -> 400;  no model chosen (LookupError) -> 409
#                       LLMError or RuntimeError (agent stuck) -> 502 {"error": "model call failed"}
#                       ok -> 200 assistant.ask(user, message);  also metrics.observe("chat_latency_seconds", seconds)
#   unknown path -> 404, known path + other method -> 405.  JSON responses: content-type "application/json".
#   For EVERY request: metrics.inc("requests_total", path=path, status=str(status))
#                      and log(log_line("request", method=..., path=..., status=..., user=<user or None>))
#   (path labels only for KNOWN paths: use path="other" for a 404, or a scanner creates infinite metric series)
# =====================================================================================================

class Service:
    def __init__(self, assistant, models, keys, limiter, metrics, log=print):
        self.assistant, self.models, self.keys = assistant, models, keys
        self.limiter, self.metrics, self.log = limiter, metrics, log
        self._server = None

    def handle(self, method, path, headers, body):  # TASK 0x09.2
        if method == "GET":
            if path.strip() == "/":
                return (200, {"content-type": "text/html; charset=utf-8"}, PAGE )
            if path.strip() == "/healthz":
                return (200, {"content-type": "application/json"}, body)
            if path.strip() == "/metrics":
                return (200, {"content-type": "text/plain", self.metrics.render()})
            if path.startswith("/api/"):
                headers = {k.lower(): v for k, v in headers.items()}
                parts = headers.get("authorization", "").split()
            
            
        raise NotImplementedError("task 0x09.2: write Service.handle in keel/service.py")

    def serve(self, host="127.0.0.1", port=0):
        from keel.api import serve
        self._server = serve(self.handle, host, port)
        return f"http://{host}:{self._server.server_address[1]}"

    def shutdown(self):
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
