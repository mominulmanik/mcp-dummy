"""
database.py — SQLite দিয়ে দোকানের ডেটা রাখার লেয়ার।
MCP-র সাথে এর কোনো সম্পর্ক নেই; শুধু ডেটা পড়া/লেখা।
"""
import os
import random
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

# SHOP_DB দিলে অন্য ফাইল (যেমন demo-র জন্য আলাদা টেস্ট ডেটাবেস)
DB_PATH = Path(os.getenv("SHOP_DB") or Path(__file__).parent / "shop.db")


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """টেবিল না থাকলে বানায়, আর খালি হলে কিছু স্যাম্পল পণ্য যোগ করে।"""
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS products (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                name        TEXT UNIQUE NOT NULL,
                name_en     TEXT,
                unit        TEXT NOT NULL DEFAULT 'pcs',
                buy_price   REAL NOT NULL,
                sell_price  REAL NOT NULL,
                stock       REAL NOT NULL DEFAULT 0,
                min_stock   REAL NOT NULL DEFAULT 5
            );
            CREATE TABLE IF NOT EXISTS sales (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id  INTEGER NOT NULL REFERENCES products(id),
                quantity    REAL NOT NULL,
                unit_price  REAL NOT NULL,
                total       REAL NOT NULL,
                profit      REAL NOT NULL,
                sale_date   TEXT NOT NULL
            );
            """
        )
        # পুরনো shop.db-তে name_en কলাম না থাকলে যোগ করে
        if "name_en" not in [c["name"] for c in conn.execute("PRAGMA table_info(products)")]:
            conn.execute("ALTER TABLE products ADD COLUMN name_en TEXT")
        if conn.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
            _seed(conn)
        for bn, en in ENGLISH_NAMES.items():
            conn.execute("UPDATE products SET name_en = ? WHERE name = ? AND name_en IS NULL", (en, bn))


# ─────────────────────── ডামি ডেটা ───────────────────────
# (নাম, ইউনিট, কেনা দাম, বিক্রি দাম, আজকের স্টক, ন্যূনতম স্টক, চাহিদা, একবারে কতটা বিক্রি হয়)
# "আজকের স্টক" সীমার নিচে রাখা পণ্যগুলো কম-স্টক অ্যালার্টে আসবে।
SAMPLE_PRODUCTS = [
    ("চাল (মিনিকেট)", "kg", 68, 75, 85, 20, 10, [1, 2, 5, 5, 10]),
    ("আটা", "kg", 52, 58, 40, 10, 6, [1, 2, 2, 5]),
    ("ময়দা", "kg", 60, 66, 18, 5, 3, [1, 1, 2]),
    ("মসুর ডাল", "kg", 110, 125, 22, 8, 6, [0.5, 1, 1, 2]),
    ("মুগ ডাল", "kg", 140, 155, 6, 5, 2, [0.5, 1]),
    ("ছোলা", "kg", 95, 105, 14, 5, 2, [0.5, 1, 2]),
    ("সয়াবিন তেল", "liter", 165, 175, 20, 5, 8, [1, 1, 2, 5]),
    ("সরিষার তেল", "liter", 260, 280, 3, 4, 2, [0.5, 1]),
    ("চিনি", "kg", 120, 130, 4, 5, 7, [0.5, 1, 1, 2]),
    ("লবণ", "kg", 38, 42, 30, 8, 5, [1, 1, 2]),
    ("ডিম", "pcs", 11, 13, 120, 30, 9, [4, 4, 6, 12, 12, 30]),
    ("পেঁয়াজ", "kg", 70, 80, 35, 10, 9, [0.5, 1, 1, 2, 3]),
    ("রসুন", "kg", 180, 200, 7, 3, 4, [0.25, 0.5, 0.5, 1]),
    ("আদা", "kg", 200, 230, 2, 3, 3, [0.25, 0.25, 0.5]),
    ("আলু", "kg", 40, 45, 60, 15, 9, [1, 2, 2, 3, 5]),
    ("হলুদ গুঁড়া (১০০ গ্রাম)", "pack", 35, 40, 25, 8, 3, [1, 1, 2]),
    ("মরিচ গুঁড়া (১০০ গ্রাম)", "pack", 40, 45, 21, 8, 3, [1, 1, 2]),
    ("জিরা (৫০ গ্রাম)", "pack", 60, 70, 9, 5, 2, [1]),
    ("চা পাতা (২০০ গ্রাম)", "pack", 95, 110, 16, 6, 4, [1, 1, 2]),
    ("তরল দুধ", "liter", 85, 95, 12, 10, 6, [0.5, 1, 1, 2]),
    ("গুঁড়া দুধ (৫০০ গ্রাম)", "pack", 380, 420, 8, 4, 2, [1]),
    ("বিস্কুট", "pack", 18, 20, 3, 10, 8, [1, 2, 2, 3, 5]),
    ("চানাচুর", "pack", 22, 25, 30, 10, 5, [1, 1, 2]),
    ("নুডলস", "pack", 18, 20, 45, 12, 6, [1, 2, 4]),
    ("মুড়ি", "kg", 80, 90, 11, 5, 3, [0.5, 1]),
    ("সুজি", "kg", 60, 70, 9, 4, 2, [0.5, 1]),
    ("সাবান", "pcs", 40, 45, 28, 10, 4, [1, 1, 2, 3]),
    ("ডিটারজেন্ট পাউডার", "kg", 120, 135, 4, 5, 3, [0.5, 1]),
    ("টুথপেস্ট", "pcs", 95, 110, 15, 5, 2, [1]),
    ("শ্যাম্পু (মিনি প্যাক)", "pcs", 4, 5, 140, 40, 5, [2, 5, 10]),
    ("কোমল পানীয় (৫০০ মিলি)", "pcs", 35, 40, 26, 12, 5, [1, 1, 2, 3]),
    ("পানির বোতল (৫০০ মিলি)", "pcs", 15, 20, 48, 24, 7, [1, 1, 2, 6]),
    ("ম্যাচ বাক্স", "pcs", 2, 3, 90, 20, 3, [1, 2, 10]),
    ("মোমবাতি", "pcs", 8, 10, 6, 10, 2, [2, 4, 6]),
    ("পাউরুটি", "pcs", 45, 50, 5, 6, 4, [1, 1, 2]),
]


# English নাম: দোকানদার English-এ লিখলেও ("5 kg rice sold") পণ্য খুঁজে পাওয়া যায়
ENGLISH_NAMES = {
    "চাল (মিনিকেট)": "Rice (Miniket)", "আটা": "Atta flour", "ময়দা": "Maida flour",
    "মসুর ডাল": "Red lentils (masoor dal)", "মুগ ডাল": "Mung dal", "ছোলা": "Chickpeas",
    "সয়াবিন তেল": "Soybean oil", "সরিষার তেল": "Mustard oil", "চিনি": "Sugar", "লবণ": "Salt",
    "ডিম": "Egg", "পেঁয়াজ": "Onion", "রসুন": "Garlic", "আদা": "Ginger", "আলু": "Potato",
    "হলুদ গুঁড়া (১০০ গ্রাম)": "Turmeric powder (100 g)", "মরিচ গুঁড়া (১০০ গ্রাম)": "Chili powder (100 g)",
    "জিরা (৫০ গ্রাম)": "Cumin (50 g)", "চা পাতা (২০০ গ্রাম)": "Tea leaves (200 g)", "তরল দুধ": "Liquid milk",
    "গুঁড়া দুধ (৫০০ গ্রাম)": "Powdered milk (500 g)", "বিস্কুট": "Biscuit", "চানাচুর": "Chanachur",
    "নুডলস": "Noodles", "মুড়ি": "Puffed rice (muri)", "সুজি": "Semolina (suji)", "সাবান": "Soap",
    "ডিটারজেন্ট পাউডার": "Detergent powder", "টুথপেস্ট": "Toothpaste", "শ্যাম্পু (মিনি প্যাক)": "Shampoo (mini pack)",
    "কোমল পানীয় (৫০০ মিলি)": "Soft drink (500 ml)", "পানির বোতল (৫০০ মিলি)": "Water bottle (500 ml)",
    "ম্যাচ বাক্স": "Matchbox", "মোমবাতি": "Candle", "পাউরুটি": "Bread",
}


def _seed(conn: sqlite3.Connection, days: int = 30) -> None:
    """৩৫টা পণ্য আর গত `days` দিনের বিক্রি বানায়। seed নির্দিষ্ট, তাই প্রতিবার একই ডেটা।"""
    rng = random.Random(2026)
    sales = []  # (পণ্যের index, পরিমাণ, তারিখ)
    weights = [p[6] for p in SAMPLE_PRODUCTS]
    for back in range(days - 1, -1, -1):
        day = (date.today() - timedelta(days=back)).isoformat()
        busy = 1.4 if (date.today() - timedelta(days=back)).weekday() in (4, 5) else 1.0  # শুক্র/শনি বেশি ভিড়
        count = int(rng.randint(14, 24) * busy) if back else rng.randint(6, 10)  # আজ দিনের অর্ধেক
        for i in rng.choices(range(len(SAMPLE_PRODUCTS)), weights=weights, k=count):
            sales.append((i, rng.choice(SAMPLE_PRODUCTS[i][7]), day))

    # টেবিলের স্টক = আজকের (বিক্রির পরের) স্টক
    for name, unit, buy, sell, stock, min_stock, _, _ in SAMPLE_PRODUCTS:
        conn.execute(
            "INSERT INTO products (name, unit, buy_price, sell_price, stock, min_stock) VALUES (?, ?, ?, ?, ?, ?)",
            (name, unit, buy, sell, stock, min_stock),
        )
    ids = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM products")}
    for i, qty, day in sales:
        name, _, buy, sell = SAMPLE_PRODUCTS[i][:4]
        conn.execute(
            "INSERT INTO sales (product_id, quantity, unit_price, total, profit, sale_date) VALUES (?, ?, ?, ?, ?, ?)",
            (ids[name], qty, sell, qty * sell, qty * (sell - buy), day),
        )


def reset_db() -> None:
    """ডেটাবেস মুছে নতুন করে ডামি ডেটা দিয়ে ভরে।"""
    DB_PATH.unlink(missing_ok=True)
    init_db()


def find_product(conn: sqlite3.Connection, name: str) -> sqlite3.Row | None:
    """বাংলা বা English নাম দিয়ে পণ্য খোঁজে।
    আগে পুরো নাম মেলায়, না মিললে আংশিক মিল (যে নাম ওই শব্দ দিয়ে শুরু, সেটা আগে)।
    'eggs' না মিললে 'egg' দিয়েও দেখে।"""
    name = name.strip()
    tries = [name] + ([name[:-1]] if name.lower().endswith("s") else [])
    for term in tries:
        row = conn.execute(
            "SELECT * FROM products WHERE name = ? OR name_en = ? COLLATE NOCASE", (term, term)
        ).fetchone()
        if row is None:
            row = conn.execute(
                "SELECT * FROM products WHERE name LIKE ?1 OR name_en LIKE ?1 "
                "ORDER BY (name LIKE ?2 OR name_en LIKE ?2) DESC, id LIMIT 1",
                (f"%{term}%", f"{term}%"),
            ).fetchone()
        if row is not None:
            return row
    return None


def today() -> str:
    return date.today().isoformat()


if __name__ == "__main__":
    # python database.py --reset   → shop.db নতুন করে ডামি ডেটা দিয়ে বানায়
    if "--reset" in sys.argv:
        reset_db()
        with get_conn() as c:
            print(f"✅ {DB_PATH.name}: {c.execute('SELECT COUNT(*) FROM products').fetchone()[0]} products, "
                  f"{c.execute('SELECT COUNT(*) FROM sales').fetchone()[0]} sales")
    else:
        print("Usage: python database.py --reset")
