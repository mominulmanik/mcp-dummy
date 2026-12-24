# Shop Inventory Manager (MCP project)

A shopkeeper tells Claude "5 kg rice sold" or "how much profit today?" in Bangla or English.
Claude uses the tools of an MCP server to update the shop's database and report back.

## How it works

No Claude API key is needed. Claude is called through the local Claude Code CLI (your own subscription),
following the team's Claude Code Bridge rules (`claude_bridge.py`).

```
 Shopkeeper --> main.py (chat app, Host)
                  |            \--> agent.py --> claude_bridge.py --> `claude -p` (Claude Code CLI)
                  v                                                   Claude decides which tool to call
             mcp_client.py  (MCP Client)
                  |  stdio (JSON-RPC messages)
                  v
             server.py  (MCP Server: tools / resources / prompts)
                  |
                  v
             database.py --> shop.db (SQLite)
```

| File | Purpose |
|---|---|
| `database.py` | SQLite tables (products, sales) and sample data |
| `server.py` | MCP server: 6 tools, 3 resources, 2 prompts |
| `mcp_client.py` | MCP client: starts the server and calls its tools, resources and prompts |
| `claude_bridge.py` | Calls Claude without an API key: system prompt in a temp file, prompt on stdin, structured output from a JSON schema |
| `agent.py` | Agent loop: runs the tools Claude asks for through the MCP client and returns the results to Claude |
| `main.py` | Chat app (Host): `@product` attaches a resource, `/prompt` runs a prompt |
| `demo_client.py` | Scripted run for T2 and T3 on a separate test database, prints PASS/FAIL |

Product names are stored in both Bangla and English, and either one works in any request.

## MCP primitives in this project

**Tools (Claude decides when to call them)**
- `add_product`: add a new product
- `restock_product`: add stock when new goods arrive
- `sell_product`: record a sale, reduce stock and warn if stock is low
- `check_stock`: stock and prices of one product
- `low_stock_alert`: list of products that are low on stock
- `daily_sales_report`: sales and profit for one day

**Resources (the app reads them as context)**
- `inventory://products`: all products (direct resource)
- `inventory://products/{name}`: one product (templated resource)
- `inventory://sales/{day}`: sales data for one day

**Prompts (the user picks them)**
- `end_of_day_summary`: summary of the day and what to order tomorrow
- `restock_plan(budget)`: what to buy, and how much, within a budget

## Setup

**1. Install Claude Code and log in:** run `claude` in a terminal, then `/login`.
If `claude` is not on your PATH (for example, you only have the VS Code extension), put its full path in `.env` in step 3.

**2. Install the dependencies** (with uv or pip)
```bash
cd inventory-mcp
uv sync                                   # with uv
# or
python3 -m venv .venv && .venv/bin/pip install "mcp[cli]>=1.9,<2" python-dotenv
```
> Note: `FastMCP` was renamed in version 2.x of the `mcp` package. This project uses `mcp<2` to match the course code.

**3. Create `.env`** (no API key, only the CLI path and the model)
```bash
cp .env.example .env
```

In the commands below, `python` means `.venv/bin/python` (or `uv run`).

## Run and test

**T1: test the server with MCP Inspector (from the terminal, needs Node.js)**
```bash
I="npx -y @modelcontextprotocol/inspector --cli .venv/bin/python server.py"
eval $I --method tools/list
eval $I --method tools/call --tool-name sell_product --tool-arg name=Egg --tool-arg quantity=12
eval $I --method tools/call --tool-name sell_product --tool-arg name=Icecream --tool-arg quantity=1   # bad input: "isError": true
```
The egg sale is recorded in `shop.db`. To restore the sample data: `python database.py --reset`.
To open Inspector in the browser: `.venv/bin/mcp dev server.py`

**T2 and T3: scripted client run**
```bash
python demo_client.py               # calls every tool, reads two resources, runs a prompt end to end with Claude
python demo_client.py --no-claude   # without Claude
```
This uses a new test database each time and does not touch `shop.db`. The full run ends with `Result: 15 passed, 0 failed`.

**T4: the full chat app with Claude**
```bash
python main.py
```
Example:
```
You: 5 kg rice and 2 litres soybean oil sold
   [tool] sell_product({"name": "rice", "quantity": 5})
   [tool] sell_product({"name": "soybean oil", "quantity": 2})
Assistant: Both sales are recorded. Total ৳725, profit ৳55.

You: ৫ কেজি চাল বিক্রি হলো              # Bangla works too, and the reply is in Bangla
You: @Sugar how much is left?           # uses a resource
You: /end_of_day_summary                # uses a prompt, reply in Bangla by default
You: /end_of_day_summary English        # the same prompt, reply in English
You: /restock_plan 5000
```

**Optional: use the same server in Claude Code or Claude Desktop**

The server is standard MCP, so it also runs in other hosts without changes. In Claude Code:
```bash
claude mcp add shop-inventory -- /full/path/inventory-mcp/.venv/bin/python /full/path/inventory-mcp/server.py
```
In Claude Desktop, open Settings > Developer > Edit Config and add this to `claude_desktop_config.json`:
```json
{
  "mcpServers": {
    "shop-inventory": {
      "command": "uv",
      "args": ["--directory", "/full/path/inventory-mcp", "run", "server.py"]
    }
  }
}
```
Restart Claude Desktop and the shop tools appear in the chat.

## Future plans

- Credit book for customers who buy on credit (`add_credit` and `pay_credit` tools)
- Weekly and monthly report resource (`inventory://sales/month/{YYYY-MM}`)
- Expiry date tracking
- Barcode search
