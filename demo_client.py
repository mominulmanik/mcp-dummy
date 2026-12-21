"""
demo_client.py — T2 আর T3-এর scripted run। আসল shop.db না ছুঁয়ে একটা নতুন টেস্ট ডেটাবেসে চলে।

  T2: client সার্ভারে কানেক্ট করে, টুলের তালিকা আনে, আর প্রতিটা টুল ঠিকভাবে কল করে
      (সাথে ভুল ইনপুটে পরিষ্কার error আসে কি না দেখে)
  T3: direct resource আর templated resource পড়ে, তারপর prompt-টা Claude দিয়ে end to end চালায়

চালানো:  python demo_client.py               (সব ধাপ)
         python demo_client.py --no-claude   (Claude ছাড়া: prompt শুধু আনা হয়, চালানো হয় না)
"""
import asyncio
import os
import sys
import tempfile

from dotenv import load_dotenv

from agent import run_turn
from mcp_client import MCPClient

load_dotenv()
PASSED, FAILED = [], []


def check(label: str, ok: bool, detail: str = ""):
    (PASSED if ok else FAILED).append(label)
    print(f"  {'PASS' if ok else 'FAIL'}  {label}" + (f"\n        {detail}" if detail else ""))


def text_of(result) -> str:
    return "\n".join(c.text for c in result.content if c.type == "text")


async def main(use_claude: bool):
    test_db = os.path.join(tempfile.mkdtemp(prefix="shop-demo-"), "demo.db")
    env = {**os.environ, "SHOP_DB": test_db}

    async with MCPClient(sys.executable, ["server.py"], env=env) as client:
        # ───────── T2: list + call each tool ─────────
        print("\n== T2: Client connects and calls the tools ==")
        tools = [t.name for t in await client.list_tools()]
        print("  tools:", tools)

        calls = [
            ("add_product", {"name": "খেজুর", "buy_price": 300, "sell_price": 340, "stock": 8, "unit": "kg", "min_stock": 3}),
            ("restock_product", {"name": "খেজুর", "quantity": 12}),
            ("sell_product", {"name": "চিনি", "quantity": 2}),
            ("check_stock", {"name": "খেজুর"}),
            ("low_stock_alert", {}),
            ("daily_sales_report", {}),
        ]
        for name, args in calls:
            r = await client.call_tool(name, args)
            check(f"{name} works", not r.isError, text_of(r).replace("\n", "\n        "))
        check("every listed tool was called", {c[0] for c in calls} == set(tools))

        print("\n  bad input must give a clear error:")
        bad = [
            ("sell_product", {"name": "আইসক্রিম", "quantity": 1}),   # পণ্য নেই
            ("sell_product", {"name": "বিস্কুট", "quantity": 500}),  # স্টকের চেয়ে বেশি
            ("restock_product", {"name": "চাল", "quantity": -3}),    # ঋণাত্মক সংখ্যা
            ("add_product", {"name": "খেজুর", "buy_price": 1, "sell_price": 2}),  # আগে থেকেই আছে
        ]
        for name, args in bad:
            r = await client.call_tool(name, args)
            check(f"{name} rejects {args}", r.isError, " ".join(text_of(r).split())[:160])

        # ───────── T3: resources + prompt ─────────
        print("\n== T3: Resources and prompt ==")
        products = await client.read_resource("inventory://products")
        check("direct resource inventory://products", isinstance(products, list) and len(products) > 0,
              f"{len(products)} products: " + ", ".join(p["name"] for p in products[:6]) + ", ...")

        one = await client.read_resource("inventory://products/চিনি")
        check("templated resource inventory://products/{name}", one.get("name") == "চিনি",
              f"{one['name']}: stock {one['stock']:g} {one['unit']}, price ৳{one['sell_price']:g}")

        prompt_names = [p.name for p in await client.list_prompts()]
        messages = await client.get_prompt("end_of_day_summary", {})
        check("prompt end_of_day_summary fetched", len(messages) > 0, f"prompts: {prompt_names}")

        if use_claude:
            print("\n  running the prompt end to end with Claude (via Claude Code CLI)...")
            history = [{"role": "user", "content": m.content.text} for m in messages]
            tool_list = await client.list_tools()
            answer = await run_turn(client, history, tool_list)
            used = [m["tool"] for m in history if m["role"] == "tool"]
            check("Claude ran the prompt and used the server's tools", bool(answer) and bool(used),
                  f"tools used: {used}")
            print("\n🤖", answer)
        else:
            print("  (skipped running the prompt with Claude: --no-claude)")

    print(f"\nResult: {len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main(use_claude="--no-claude" not in sys.argv))
