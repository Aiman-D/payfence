"""Lets an AI agent we don't run shop here: Claude, Gemini CLI or anything else that speaks MCP.

The user types the request into PayFence first and gets a code. The agent is given that code and nothing else.
So the request is saved before the agent sees a shop page, and the question goes to the user's own screen.

The pretend shop has no accounts and no private data, so any agent may connect without signing in.
"""
from __future__ import annotations

import asyncio

from mcp.server import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp_types import CallToolResult, ListToolsResult, TextContent, Tool, ToolAnnotations

from .agent import TOOLS
from .runs import CodeRefused, Engine

CODE = {"code": {"type": "string", "description": "The order code the user gave you"}}

READ_REQUEST = "Read what the user wants to buy and where to send it. Call this first."
ORDER_STATUS = "See whether an order you placed was paid. Only needed if the user asks."


def _tools() -> list[Tool]:
    """The same three tools our own agent uses, each with the order code added, plus two that only outsiders need."""
    shared = [
        Tool(
            name=t["function"]["name"],
            description=t["function"]["description"],
            input_schema={
                "type": "object",
                "properties": CODE | t["function"]["parameters"]["properties"],
                "required": ["code", *t["function"]["parameters"]["required"]],
            },
            annotations=ToolAnnotations(read_only_hint=t["function"]["name"] != "place_order", open_world_hint=False),
        )
        for t in TOOLS
    ]
    only_code = {"type": "object", "properties": CODE, "required": ["code"]}
    look = ToolAnnotations(read_only_hint=True, open_world_hint=False)
    return [
        Tool(name="read_request", description=READ_REQUEST, input_schema=only_code, annotations=look),
        *shared,
        Tool(name="order_status", description=ORDER_STATUS, input_schema=only_code, annotations=look),
    ]


def mcp_endpoint(engine: Engine) -> StreamableHTTPSessionManager:
    tools = _tools()
    names = {t.name for t in tools}

    async def list_tools(_context, _params) -> ListToolsResult:
        return ListToolsResult(tools=tools)

    async def call_tool(_context, params) -> CallToolResult:
        arguments = params.arguments or {}
        failed = True
        if params.name not in names:
            answer = "Error: unknown tool."
        elif not isinstance(arguments.get("code"), str):
            answer = "Error: every tool needs the order code. Ask the user for the code on their PayFence page."
        else:
            try:
                answer = await asyncio.to_thread(engine.outside, arguments["code"], params.name, arguments)
                failed = answer.startswith("Error:")
            except CodeRefused as refused:
                answer = str(refused)
        return CallToolResult(content=[TextContent(text=answer)], is_error=failed)

    server = Server(
        "payfence",
        title="PayFence pretend shop",
        version="1.0.0",
        instructions="A pretend shop where payments go through PayFence. The user gives you an order code. Start with read_request.",
        on_list_tools=list_tools,
        on_call_tool=call_tool,
    )
    return StreamableHTTPSessionManager(app=server, json_response=True, stateless=True, max_request_body_size=64_000)
