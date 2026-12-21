# 🛒 ছোট দোকানের ইনভেন্টরি ম্যানেজার — MCP প্রজেক্ট

দোকানদার বাংলা বা English-এ Claude-কে বলবে "৫ কেজি চাল বিক্রি হলো" / "5 kg rice sold" বা "আজ কত লাভ হলো?",
আর Claude নিজে MCP সার্ভারের টুল ব্যবহার করে ডেটাবেস আপডেট করবে আর রিপোর্ট দেবে।

## পুরো সিস্টেম কীভাবে কাজ করে

Claude API key লাগে না। Claude-কে ডাকা হয় লোকাল Claude Code CLI দিয়ে (নিজের subscription),
team-এর Claude Code Bridge নিয়ম মেনে (`claude_bridge.py`)।

```
 দোকানদার ──▶ main.py (চ্যাট অ্যাপ, Host)
                  │            └──▶ agent.py ──▶ claude_bridge.py ──▶ `claude -p` (Claude Code CLI)
                  ▼                                                   কোন টুল কল হবে Claude ঠিক করে
             mcp_client.py  (MCP Client)
                  │  stdio (JSON-RPC মেসেজ)
                  ▼
             server.py  (MCP Server: tools / resources / prompts)
                  │
                  ▼
             database.py ──▶ shop.db (SQLite)
```

| ফাইল | কাজ |
|---|---|
| `database.py` | SQLite টেবিল (products, sales) আর স্যাম্পল ডেটা |
| `server.py` | **MCP সার্ভার** — ৬টা tool, ৩টা resource, ২টা prompt |
| `mcp_client.py` | **MCP ক্লায়েন্ট** — সার্ভার চালু করে, tool/resource/prompt কল করে |
| `claude_bridge.py` | API key ছাড়া Claude: system prompt temp file-এ, prompt stdin-এ, JSON schema দিয়ে structured output |
| `agent.py` | agent loop — Claude টুল চাইলে MCP client দিয়ে কল করে, ফলাফল Claude-কে ফেরত দেয় |
| `main.py` | চ্যাট অ্যাপ (Host) — `@পণ্য` দিয়ে resource, `/prompt` দিয়ে prompt |
| `demo_client.py` | T2 + T3-এর scripted run (আলাদা টেস্ট ডেটাবেসে, PASS/FAIL দেখায়) |

## MCP-র তিনটা primitive এই প্রজেক্টে

**Tools (Claude নিজে সিদ্ধান্ত নিয়ে কল করে)**
- `add_product` — নতুন পণ্য যোগ
- `restock_product` — নতুন মাল এলে স্টক বাড়ানো
- `sell_product` — বিক্রি রেকর্ড, স্টক কমানো, কম হলে সাথে সাথে সতর্কতা
- `check_stock` — একটা পণ্যের স্টক ও দাম
- `low_stock_alert` — কম স্টকের তালিকা
- `daily_sales_report` — দিনের বিক্রি ও লাভ

**Resources (অ্যাপ ডেটা পড়ে context হিসেবে দেয়)**
- `inventory://products` — সব পণ্য (direct resource)
- `inventory://products/{name}` — একটা পণ্য (templated resource)
- `inventory://sales/{day}` — একদিনের বিক্রির ডেটা

**Prompts (ইউজার বেছে নেয়)**
- `end_of_day_summary` — দিন শেষের সারাংশ ও কাল কী অর্ডার দিতে হবে
- `restock_plan(budget)` — বাজেটের মধ্যে কোন মাল কতটা কিনবে

## সেটআপ (ধাপে ধাপে)

**১. Claude Code ইনস্টল করে লগইন করো।** টার্মিনালে `claude` চালিয়ে `/login`।
`claude` PATH-এ না থাকলে (যেমন শুধু VS Code extension থাকলে) পরে `.env`-এ পুরো পাথ দিতে হবে।

**২. ডিপেনডেন্সি ইনস্টল করো** (uv অথবা pip, যেকোনো একটা)
```bash
cd inventory-mcp
uv sync                                   # uv থাকলে
# অথবা
python3 -m venv .venv && .venv/bin/pip install "mcp[cli]>=1.9,<2" python-dotenv
```
> নোট: `mcp` প্যাকেজের ২.x ভার্সনে `FastMCP` এর নাম বদলে গেছে। কোর্সের কোডের সাথে মিল রাখতে `mcp<2`।

**৩. `.env` বানাও** (কোনো API key নেই, শুধু CLI-র পাথ আর মডেল)
```bash
cp .env.example .env
```

নিচের কমান্ডে `python` মানে `.venv/bin/python` (অথবা `uv run`)।

## চালানো ও টেস্ট

**T1 — MCP Inspector দিয়ে সার্ভার টেস্ট (terminal থেকে, Node.js লাগে)**
```bash
I="npx -y @modelcontextprotocol/inspector --cli .venv/bin/python server.py"
eval $I --method tools/list
eval $I --method tools/call --tool-name sell_product --tool-arg name=ডিম --tool-arg quantity=12
eval $I --method tools/call --tool-name sell_product --tool-arg name=আইসক্রিম --tool-arg quantity=1   # ভুল ইনপুট → "isError": true
```
ব্রাউজারে Inspector খুলতে চাইলে: `.venv/bin/mcp dev server.py`

**T2 + T3 — scripted client run**
```bash
python demo_client.py               # সব টুল কল, দুটো resource পড়া, prompt Claude দিয়ে end to end
python demo_client.py --no-claude   # Claude ছাড়া
```
আসল `shop.db` ছোঁয় না; প্রতিবার নতুন টেস্ট ডেটাবেসে চলে। শেষে `Result: 15 passed, 0 failed`।

**T4 — পুরো চ্যাট অ্যাপ (Claude সহ)**
```bash
python main.py
```
উদাহরণ:
```
👤 ৫ কেজি চাল আর ২ লিটার তেল বিক্রি হলো
   🔧 sell_product({"name": "চাল", "quantity": 5})
   🔧 sell_product({"name": "তেল", "quantity": 2})
🤖 দুটো বিক্রিই রেকর্ড হয়েছে... সব মিলিয়ে বিক্রি ৳৭২৫ এবং লাভ ৳৫৫।

👤 @চিনি এর দাম কত আর কতটা আছে?        ← resource ব্যবহার
👤 /end_of_day_summary                  ← prompt ব্যবহার
👤 /restock_plan 5000
👤 Which items are running low?          ← English-এ লিখলে English-এ উত্তর
👤 /end_of_day_summary English          ← prompt-এর উত্তর English-এ
```

**অতিরিক্ত — একই সার্ভার Claude Code বা Claude Desktop-এ সরাসরি**

সার্ভারটা স্ট্যান্ডার্ড MCP, তাই কোনো পরিবর্তন ছাড়াই অন্য host-এও চলে। Claude Code-এ:
```bash
claude mcp add shop-inventory -- /পুরো/পাথ/inventory-mcp/.venv/bin/python /পুরো/পাথ/inventory-mcp/server.py
```
Claude Desktop → Settings → Developer → Edit Config, তারপর `claude_desktop_config.json`-এ:
```json
{
  "mcpServers": {
    "shop-inventory": {
      "command": "uv",
      "args": ["--directory", "/পুরো/পাথ/inventory-mcp", "run", "server.py"]
    }
  }
}
```
Claude Desktop রিস্টার্ট করলে চ্যাটে সরাসরি দোকানের টুলগুলো পাওয়া যাবে।

## প্রেজেন্টেশনের জন্য ডেমো স্ক্রিপ্ট (৫ মিনিট)

1. **সমস্যা বলো (৩০ সেকেন্ড):** ছোট দোকানে খাতায় হিসাব রাখা হয়, কোন মাল শেষ হচ্ছে বোঝা যায় না।
2. **আর্কিটেকচার দেখাও (১ মিনিট):** উপরের ডায়াগ্রাম, আর বলো কোনটা tool, কোনটা resource, কোনটা prompt, কেন।
3. **Inspector-এ টুল দেখাও (১ মিনিট)।**
4. **লাইভ চ্যাট (২ মিনিট):** কয়েকটা বিক্রি → বিস্কুট বেশি বিক্রি করতে গিয়ে error → কম-স্টক সতর্কতা → `/end_of_day_summary`।
5. **ভবিষ্যতে কী যোগ করা যায় (৩০ সেকেন্ড):** নিচের তালিকা দেখো।

## আরও যা যোগ করতে পারো (বোনাস)

- বাকি খাতা: কাস্টমারের বাকি (`add_credit`, `pay_credit` টুল)
- সাপ্তাহিক/মাসিক রিপোর্ট resource (`inventory://sales/month/{YYYY-MM}`)
- মেয়াদ (expiry date) ট্র্যাক করা
- বারকোড দিয়ে পণ্য খোঁজা
