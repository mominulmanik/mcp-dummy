"""
server.py — দোকানের ইনভেন্টরি MCP সার্ভার।

এখানে MCP-র তিনটা primitive আছে:
  • Tools     (model-controlled): Claude নিজে সিদ্ধান্ত নিয়ে কল করে — স্টক যোগ, বিক্রি ইত্যাদি
  • Resources (app-controlled):   অ্যাপ/ক্লায়েন্ট ডেটা পড়ে Claude-কে context দেয়
  • Prompts   (user-controlled):  ইউজার বেছে নেয় এমন রেডিমেড নির্দেশনা

চালানো:  uv run server.py      (stdio দিয়ে চলে, ক্লায়েন্ট নিজেই এটা চালু করে)
টেস্ট:   uv run mcp dev server.py   (ব্রাউজারে MCP Inspector খুলবে)
"""
import json
from urllib.parse import unquote

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from database import find_product, get_conn, init_db, today

mcp = FastMCP("ShopInventory", log_level="WARNING")
init_db()


def n(x: float) -> str:
    """5.0 → '5', 2.5 → '2.5'"""
    return f"{x:g}"


# ─────────────────────────── TOOLS ───────────────────────────

@mcp.tool(name="add_product", description="দোকানে নতুন পণ্য যোগ করে। Adds a new product to the shop.")
def add_product(
    name: str = Field(description="পণ্যের বাংলা নাম, যেমন 'চিনি' (Bangla name)"),
    buy_price: float = Field(description="প্রতি ইউনিট কেনা দাম (টাকা)"),
    sell_price: float = Field(description="প্রতি ইউনিট বিক্রি দাম (টাকা)"),
    stock: float = Field(default=0, description="শুরুর স্টক"),
    unit: str = Field(default="pcs", description="ইউনিট: kg, liter, pcs, pack"),
    min_stock: float = Field(default=5, description="এর নিচে নামলে কম-স্টক অ্যালার্ট"),
    name_en: str = Field(default="", description="English name, e.g. 'Sugar' (optional)"),
) -> str:
    with get_conn() as conn:
        if conn.execute("SELECT 1 FROM products WHERE name = ?", (name,)).fetchone():
            raise ValueError(f"'{name}' আগে থেকেই আছে। স্টক বাড়াতে restock_product ব্যবহার করো।")
        conn.execute(
            "INSERT INTO products (name, name_en, unit, buy_price, sell_price, stock, min_stock) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (name, name_en or None, unit, buy_price, sell_price, stock, min_stock),
        )
    return f"✅ '{name}' যোগ হয়েছে — স্টক {n(stock)} {unit}, বিক্রি দাম ৳{n(sell_price)}"


@mcp.tool(name="restock_product", description="কোনো পণ্যের স্টক বাড়ায় (নতুন মাল এলে)।")
def restock_product(
    name: str = Field(description="পণ্যের নাম"),
    quantity: float = Field(gt=0, description="কত ইউনিট এসেছে"),
) -> str:
    with get_conn() as conn:
        p = find_product(conn, name)
        if p is None:
            raise ValueError(f"'{name}' নামে কোনো পণ্য নেই।")
        conn.execute("UPDATE products SET stock = stock + ? WHERE id = ?", (quantity, p["id"]))
        new_stock = p["stock"] + quantity
    return f"📦 '{p['name']}' এর স্টক এখন {n(new_stock)} {p['unit']}"


@mcp.tool(name="sell_product", description="বিক্রি রেকর্ড করে এবং স্টক কমায়।")
def sell_product(
    name: str = Field(description="পণ্যের নাম"),
    quantity: float = Field(gt=0, description="কত ইউনিট বিক্রি হলো"),
) -> str:
    with get_conn() as conn:
        p = find_product(conn, name)
        if p is None:
            raise ValueError(f"'{name}' নামে কোনো পণ্য নেই।")
        if p["stock"] < quantity:
            raise ValueError(f"স্টকে মাত্র {n(p['stock'])} {p['unit']} '{p['name']}' আছে।")

        total = quantity * p["sell_price"]
        profit = quantity * (p["sell_price"] - p["buy_price"])
        conn.execute("UPDATE products SET stock = stock - ? WHERE id = ?", (quantity, p["id"]))
        conn.execute(
            "INSERT INTO sales (product_id, quantity, unit_price, total, profit, sale_date) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (p["id"], quantity, p["sell_price"], total, profit, today()),
        )
        left = p["stock"] - quantity

    msg = f"🧾 {n(quantity)} {p['unit']} '{p['name']}' বিক্রি — মোট ৳{total:.0f}, লাভ ৳{profit:.0f}। বাকি স্টক {n(left)}"
    if left <= p["min_stock"]:
        msg += f"\n⚠️ সতর্কতা: '{p['name']}' এর স্টক কম ({n(left)})! তাড়াতাড়ি অর্ডার দাও।"
    return msg


@mcp.tool(name="check_stock", description="একটা পণ্যের বর্তমান স্টক ও দাম দেখায়।")
def check_stock(name: str = Field(description="পণ্যের নাম")) -> str:
    with get_conn() as conn:
        p = find_product(conn, name)
    if p is None:
        raise ValueError(f"'{name}' নামে কোনো পণ্য নেই।")
    return json.dumps(dict(p), ensure_ascii=False)


@mcp.tool(name="low_stock_alert", description="যেসব পণ্যের স্টক ন্যূনতম সীমার নিচে, তাদের তালিকা দেয়।")
def low_stock_alert() -> str:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT name, stock, min_stock, unit FROM products WHERE stock <= min_stock"
        ).fetchall()
    if not rows:
        return "✅ সব পণ্যের স্টক ঠিক আছে।"
    return "\n".join(f"⚠️ {r['name']}: {n(r['stock'])} {r['unit']} (সীমা {n(r['min_stock'])})" for r in rows)


@mcp.tool(name="daily_sales_report", description="নির্দিষ্ট দিনের বিক্রি ও লাভের রিপোর্ট দেয়।")
def daily_sales_report(
    day: str = Field(default="", description="তারিখ YYYY-MM-DD; খালি রাখলে আজকের"),
) -> str:
    day = day or today()
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT p.name, p.unit, SUM(s.quantity) qty, SUM(s.total) total, SUM(s.profit) profit
               FROM sales s JOIN products p ON p.id = s.product_id
               WHERE s.sale_date = ? GROUP BY p.id ORDER BY total DESC""",
            (day,),
        ).fetchall()
    if not rows:
        return f"{day} তারিখে কোনো বিক্রি হয়নি।"
    lines = [f"📊 {day} এর বিক্রি রিপোর্ট"]
    for r in rows:
        lines.append(f"• {r['name']}: {n(r['qty'])} {r['unit']} → ৳{r['total']:.0f} (লাভ ৳{r['profit']:.0f})")
    lines.append(f"মোট বিক্রি: ৳{sum(r['total'] for r in rows):.0f} | মোট লাভ: ৳{sum(r['profit'] for r in rows):.0f}")
    return "\n".join(lines)


# ───────────────────────── RESOURCES ─────────────────────────

@mcp.resource("inventory://products", mime_type="application/json")
def list_products() -> str:
    """সব পণ্যের তালিকা (direct resource — স্থির URI)।"""
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM products ORDER BY name").fetchall()
    return json.dumps([dict(r) for r in rows], ensure_ascii=False)


@mcp.resource("inventory://products/{name}", mime_type="application/json")
def product_detail(name: str) -> str:
    """একটা পণ্যের বিস্তারিত (templated resource — URI-তে প্যারামিটার)।"""
    name = unquote(name)  # বাংলা নাম URI-তে %E0.. হয়ে আসে
    with get_conn() as conn:
        p = find_product(conn, name)
    if p is None:
        raise ValueError(f"'{name}' নামে কোনো পণ্য নেই।")
    return json.dumps(dict(p), ensure_ascii=False)


@mcp.resource("inventory://sales/{day}", mime_type="application/json")
def sales_on_day(day: str) -> str:
    """নির্দিষ্ট দিনের সব বিক্রির কাঁচা ডেটা।"""
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT p.name, s.quantity, s.total, s.profit FROM sales s
               JOIN products p ON p.id = s.product_id WHERE s.sale_date = ?""",
            (day,),
        ).fetchall()
    return json.dumps([dict(r) for r in rows], ensure_ascii=False)


# ────────────────────────── PROMPTS ──────────────────────────

@mcp.prompt(name="end_of_day_summary", description="দিন শেষে দোকানের সারাংশ ও পরামর্শ। End-of-day summary.")
def end_of_day_summary(
    language: str = Field(default="Bangla", description="উত্তরের ভাষা: Bangla বা English"),
) -> str:
    return (
        "Help the shop owner close the day:\n"
        "1. Use the daily_sales_report tool to see today's sales.\n"
        "2. Use the low_stock_alert tool to see which items are running low.\n"
        f"3. In {language}, briefly say: today's total sales and profit, the best-selling items, "
        "and what to order tomorrow morning."
    )


@mcp.prompt(name="restock_plan", description="বাজেটের মধ্যে কী কিনতে হবে তার পরিকল্পনা। Restock plan for a budget.")
def restock_plan(
    budget: str = Field(description="অর্ডারের জন্য বাজেট (টাকা) / budget in Taka"),
    language: str = Field(default="Bangla", description="উত্তরের ভাষা: Bangla বা English"),
) -> str:
    return (
        f"I have ৳{budget} to buy new stock. Use the low_stock_alert and check_stock tools "
        "to decide how many units of which items to buy (use each item's buy_price). "
        "Put low-stock items first and keep the total within the budget. "
        f"Answer in {language}, as a simple table."
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")
