"""
main.py — দোকানদারের চ্যাট অ্যাপ (Host)। Claude API key লাগে না:
Claude-কে ডাকা হয় লোকাল Claude Code CLI দিয়ে (claude_bridge.py)।

চালানো:  python main.py
কমান্ড:
  বাংলা বা English-এ লেখো   → "৫ কেজি চাল বিক্রি হলো" / "5 kg rice sold"  (Claude নিজে টুল কল করবে) [Tools]
  @পণ্যের_নাম               → সেই পণ্যের resource পড়ে প্রশ্নের সাথে জুড়ে দেয়      [Resources]
  /prompts                   → সার্ভারের prompt-এর তালিকা                         [Prompts]
  /end_of_day_summary        → prompt চালায়
  /restock_plan 5000         → আর্গুমেন্টসহ prompt চালায়
  /end_of_day_summary English   /restock_plan 5000 English   → English-এ উত্তর
  exit                       → বের হওয়া
"""
import asyncio
import json
import re
import sys

from dotenv import load_dotenv

from agent import run_turn
from claude_bridge import ClaudeBridgeError
from mcp_client import MCPClient

load_dotenv()


async def main():
    async with MCPClient(sys.executable, ["server.py"]) as client:
        tools = await client.list_tools()
        prompts = {p.name: p for p in await client.list_prompts()}
        history: list[dict] = []
        print("🛒 দোকানের অ্যাসিস্ট্যান্ট চালু / Shop assistant ready.")
        print("   বাংলা বা English-এ লিখুন / Type in Bangla or English. 'exit' = বের হওয়া / quit\n")

        while True:
            text = input("👤 ").strip()
            if text.lower() in {"exit", "quit"}:
                break
            if not text:
                continue

            # ---- Prompts (user-controlled) ----
            if text == "/prompts":
                for p in prompts.values():
                    print(f"  /{p.name} — {p.description}")
                continue
            start = len(history)  # error হলে এই টার্ন বাদ দিতে
            if text.startswith("/"):
                name, *rest = text[1:].split()
                if name not in prompts:
                    print("  এই নামে কোনো prompt নেই / No such prompt. /prompts দেখুন।")
                    continue
                arg_names = [a.name for a in (prompts[name].arguments or [])]
                for m in await client.get_prompt(name, dict(zip(arg_names, rest))):
                    history.append({"role": "user", "content": m.content.text})

            # ---- Resources (app-controlled): @পণ্য লিখলে তার ডেটা context-এ যায় ----
            else:
                context = ""
                for mention in re.findall(r"@(\S+)", text):
                    try:
                        data = await client.read_resource(f"inventory://products/{mention}")
                        context += f"\n<product>{json.dumps(data, ensure_ascii=False)}</product>"
                    except Exception:
                        print(f"  ('{mention}' পাওয়া যায়নি / not found)")
                history.append({"role": "user", "content": text + context})

            # ---- Tools (model-controlled) ----
            try:
                print("\n🤖", await run_turn(client, history, tools), "\n")
            except ClaudeBridgeError as e:
                del history[start:]
                print(f"  ⚠️ Claude-কে ডাকা যায়নি / Could not reach Claude: {e}\n")


if __name__ == "__main__":
    asyncio.run(main())
