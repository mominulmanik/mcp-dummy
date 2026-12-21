"""
mcp_client.py — MCP ক্লায়েন্ট। সার্ভার চালু করে তার সাথে কথা বলে।
এটা AI নিয়ে কিছু জানে না; শুধু MCP প্রোটোকলের কাজগুলো করে।
"""
import json
from contextlib import AsyncExitStack

from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import stdio_client
from pydantic import AnyUrl


class MCPClient:
    def __init__(self, command: str, args: list[str], env: dict[str, str] | None = None):
        self._params = StdioServerParameters(command=command, args=args, env=env)
        self._stack = AsyncExitStack()
        self.session: ClientSession | None = None

    async def connect(self):
        read, write = await self._stack.enter_async_context(stdio_client(self._params))
        self.session = await self._stack.enter_async_context(ClientSession(read, write))
        await self.session.initialize()

    async def cleanup(self):
        await self._stack.aclose()

    async def __aenter__(self):
        await self.connect()
        return self

    async def __aexit__(self, *exc):
        await self.cleanup()

    # ---- Tools ----
    async def list_tools(self) -> list[types.Tool]:
        return (await self.session.list_tools()).tools

    async def call_tool(self, name: str, args: dict) -> types.CallToolResult:
        return await self.session.call_tool(name, args)

    # ---- Resources ----
    async def read_resource(self, uri: str):
        result = await self.session.read_resource(AnyUrl(uri))
        content = result.contents[0]
        if isinstance(content, types.TextResourceContents):
            if content.mimeType == "application/json":
                return json.loads(content.text)
            return content.text

    # ---- Prompts ----
    async def list_prompts(self) -> list[types.Prompt]:
        return (await self.session.list_prompts()).prompts

    async def get_prompt(self, name: str, args: dict[str, str]):
        return (await self.session.get_prompt(name, args)).messages
