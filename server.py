import json
from urllib.parse import unquote

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from database import find_product, get_conn, init_db, today

mcp = FastMCP("ShopInventory", log_level="WARNING")
init_db()


def n(x: float) -> str:
    return f"{x:g}"


@mcp.tool(name="add_product", description="Adds a new product to the shop.")
def add_product(
    name: str = Field(description="Bangla product name, e.g. 'চিনি'"),
    buy_price: float = Field(description="Buy price per unit (Taka)"),
    sell_price: float = Field(description="Sell price per unit (Taka)"),
    stock: float = Field(default=0, description="Opening stock"),
    unit: str = Field(default="pcs", description="Unit: kg, liter, pcs, pack"),
    min_stock: float = Field(default=5, description="Low-stock alert at or below this level"),
    name_en: str = Field(default="", description="English name, e.g. 'Sugar' (optional)"),
) -> str:
    with get_conn() as conn:
        if conn.execute("SELECT 1 FROM products WHERE name = ?", (name,)).fetchone():
            raise ValueError(f"'{name}' already exists. Use restock_product to add stock.")
        conn.execute(
            "INSERT INTO products (name, name_en, unit, buy_price, sell_price, stock, min_stock) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (name, name_en or None, unit, buy_price, sell_price, stock, min_stock),
        )
    return f"Added '{name}': stock {n(stock)} {unit}, sell price ৳{n(sell_price)}"


@mcp.tool(name="restock_product", description="Adds stock to a product when new goods arrive.")
def restock_product(
    name: str = Field(description="Product name, Bangla or English"),
    quantity: float = Field(gt=0, description="Units received"),
) -> str:
    with get_conn() as conn:
        p = find_product(conn, name)
        if p is None:
            raise ValueError(f"No product named '{name}'.")
        conn.execute("UPDATE products SET stock = stock + ? WHERE id = ?", (quantity, p["id"]))
        new_stock = p["stock"] + quantity
    return f"'{p['name']}' stock is now {n(new_stock)} {p['unit']}"


@mcp.tool(name="sell_product", description="Records a sale and reduces stock.")
def sell_product(
    name: str = Field(description="Product name, Bangla or English"),
    quantity: float = Field(gt=0, description="Units sold"),
) -> str:
    with get_conn() as conn:
        p = find_product(conn, name)
        if p is None:
            raise ValueError(f"No product named '{name}'.")
        if p["stock"] < quantity:
            raise ValueError(f"Only {n(p['stock'])} {p['unit']} of '{p['name']}' in stock.")

        total = quantity * p["sell_price"]
        profit = quantity * (p["sell_price"] - p["buy_price"])
        conn.execute("UPDATE products SET stock = stock - ? WHERE id = ?", (quantity, p["id"]))
        conn.execute(
            "INSERT INTO sales (product_id, quantity, unit_price, total, profit, sale_date) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (p["id"], quantity, p["sell_price"], total, profit, today()),
        )
        left = p["stock"] - quantity

    msg = f"Sold {n(quantity)} {p['unit']} of '{p['name']}': total ৳{total:.0f}, profit ৳{profit:.0f}. Stock left: {n(left)}"
    if left <= p["min_stock"]:
        msg += f"\nWarning: '{p['name']}' is low on stock ({n(left)}). Order soon."
    return msg


@mcp.tool(name="check_stock", description="Shows the current stock and prices of one product.")
def check_stock(name: str = Field(description="Product name, Bangla or English")) -> str:
    with get_conn() as conn:
        p = find_product(conn, name)
    if p is None:
        raise ValueError(f"No product named '{name}'.")
    return json.dumps(dict(p), ensure_ascii=False)


@mcp.tool(name="low_stock_alert", description="Lists products at or below their minimum stock level.")
def low_stock_alert() -> str:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT name, stock, min_stock, unit FROM products WHERE stock <= min_stock"
        ).fetchall()
    if not rows:
        return "All products have enough stock."
    return "\n".join(f"{r['name']}: {n(r['stock'])} {r['unit']} (minimum {n(r['min_stock'])})" for r in rows)


@mcp.tool(name="daily_sales_report", description="Reports sales and profit for one day.")
def daily_sales_report(
    day: str = Field(default="", description="Date as YYYY-MM-DD; empty means today"),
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
        return f"No sales on {day}."
    lines = [f"Sales report for {day}"]
    for r in rows:
        lines.append(f"- {r['name']}: {n(r['qty'])} {r['unit']}, ৳{r['total']:.0f} (profit ৳{r['profit']:.0f})")
    lines.append(f"Total sales: ৳{sum(r['total'] for r in rows):.0f} | Total profit: ৳{sum(r['profit'] for r in rows):.0f}")
    return "\n".join(lines)


@mcp.resource("inventory://products", mime_type="application/json", description="All products")
def list_products() -> str:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM products ORDER BY name").fetchall()
    return json.dumps([dict(r) for r in rows], ensure_ascii=False)


@mcp.resource("inventory://products/{name}", mime_type="application/json", description="One product by Bangla or English name")
def product_detail(name: str) -> str:
    name = unquote(name)
    with get_conn() as conn:
        p = find_product(conn, name)
    if p is None:
        raise ValueError(f"No product named '{name}'.")
    return json.dumps(dict(p), ensure_ascii=False)


@mcp.resource("inventory://sales/{day}", mime_type="application/json", description="All sales on one day (YYYY-MM-DD)")
def sales_on_day(day: str) -> str:
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT p.name, s.quantity, s.total, s.profit FROM sales s
               JOIN products p ON p.id = s.product_id WHERE s.sale_date = ?""",
            (day,),
        ).fetchall()
    return json.dumps([dict(r) for r in rows], ensure_ascii=False)


@mcp.prompt(name="end_of_day_summary", description="End-of-day summary.")
def end_of_day_summary(
    language: str = Field(default="Bangla", description="Reply language: Bangla or English"),
) -> str:
    return (
        "Help the shop owner close the day:\n"
        "1. Use the daily_sales_report tool to see today's sales.\n"
        "2. Use the low_stock_alert tool to see which items are running low.\n"
        f"3. In {language}, briefly say: today's total sales and profit, the best-selling items, "
        "and what to order tomorrow morning."
    )


@mcp.prompt(name="restock_plan", description="Restock plan for a budget.")
def restock_plan(
    budget: str = Field(description="Budget for the order (Taka)"),
    language: str = Field(default="Bangla", description="Reply language: Bangla or English"),
) -> str:
    return (
        f"I have ৳{budget} to buy new stock. Use the low_stock_alert and check_stock tools "
        "to decide how many units of which items to buy (use each item's buy_price). "
        "Put low-stock items first and keep the total within the budget. "
        f"Answer in {language}, as a simple table."
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")
