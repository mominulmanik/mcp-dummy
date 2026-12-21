"""
agent.py — Claude + MCP agent loop (API key ছাড়া, claude_bridge দিয়ে)।

প্রতি ধাপে Claude একটা JSON দেয়:
  {"action": "tool_call", "tool": "...", "arguments": {...}}  → আমাদের MCP client টুলটা কল করে
  {"action": "answer", "text": "..."}                         → দোকানদারকে চূড়ান্ত উত্তর
টুলের ফলাফল আবার Claude-কে দেওয়া হয়, যতক্ষণ না Claude উত্তর দেয়।
"""
import json

from claude_bridge import ask_claude
from mcp_client import MCPClient

MAX_STEPS = 8

BASE_SYSTEM = (
    "You are the assistant of a small grocery shop in Bangladesh.\n"
    "LANGUAGE: reply in the language of the shopkeeper's latest message. Bangla message -> Bangla reply; "
    "English message -> English reply; Banglish (Bangla in Latin letters) -> simple Bangla or Banglish. "
    "If a request names a language, use that. Tool results are partly in Bangla; translate them when "
    "replying in English (for example 'চিনি' -> Sugar). Show money in Taka (৳).\n"
    "PRODUCTS: every product has a Bangla name and an English name; tools accept either, so pass the "
    "item name as the shopkeeper wrote it (for example 'rice' or 'চাল').\n"
    "DATA: read or change shop data only through the tools below; never make up numbers.\n"
    "Each step, do exactly one thing: call one tool (action=tool_call, tool, arguments) or give the "
    "final answer (action=answer, text). You get the tool result in the next message. "
    "If a tool returns an error, explain it to the shopkeeper in simple words.\n\n"
    "Available tools (name, description, JSON input schema):\n"
)


def build_system(tools) -> str:
    specs = [{"name": t.name, "description": t.description, "input_schema": t.inputSchema} for t in tools]
    return BASE_SYSTEM + json.dumps(specs, ensure_ascii=False, indent=1)


def build_schema(tools) -> dict:
    return {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["tool_call", "answer"]},
            "tool": {"type": "string", "enum": [t.name for t in tools]},
            "arguments": {"type": "object"},
            "text": {"type": "string"},
        },
        "required": ["action"],
    }


def render(history: list[dict]) -> str:
    """কথোপকথনকে Claude-এর জন্য টেক্সটে সাজায়।"""
    parts = []
    for m in history:
        if m["role"] == "user":
            parts.append(f"<shopkeeper>\n{m['content']}\n</shopkeeper>")
        elif m["role"] == "assistant":
            parts.append(f"<assistant>\n{m['content']}\n</assistant>")
        else:
            parts.append(f"<tool_result tool='{m['tool']}' is_error='{m['is_error']}'>\n{m['content']}\n</tool_result>")
    return "\n\n".join(parts) + "\n\nGive your next step as JSON."


async def run_turn(client: MCPClient, history: list[dict], tools, verbose: bool = True) -> str:
    """history-তে শেষ ইউজার মেসেজ থাকে; Claude উত্তর দেওয়া পর্যন্ত টুল চালায়।"""
    system, schema = build_system(tools), build_schema(tools)
    for _ in range(MAX_STEPS):
        step = ask_claude(system, render(history), schema)

        if step.get("action") != "tool_call":
            answer = step.get("text", "").strip()
            history.append({"role": "assistant", "content": answer})
            return answer

        name, args = step.get("tool"), step.get("arguments") or {}
        if verbose:
            print(f"   🔧 {name}({json.dumps(args, ensure_ascii=False)})")
        history.append({"role": "assistant", "content": f"tool_call {name} {json.dumps(args, ensure_ascii=False)}"})
        result = await client.call_tool(name, args)
        text = "\n".join(c.text for c in result.content if c.type == "text")
        history.append({"role": "tool", "tool": name, "is_error": bool(result.isError), "content": text})

    answer = "দুঃখিত, অনেকগুলো ধাপ লেগে যাচ্ছে। প্রশ্নটা একটু ভেঙে বলবে? / Sorry, that took too many steps. Could you ask in smaller parts?"
    history.append({"role": "assistant", "content": answer})
    return answer
