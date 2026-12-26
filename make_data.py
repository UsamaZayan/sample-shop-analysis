"""Makes a year of made-up orders for Sample Shop, then exports them the messy way real shops do.

Writes data/raw/ (what a client would send) and data/truth/ (the answers).
Only check.py reads data/truth/. The analysis never does.
"""
import csv
import json
import math
import random
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

rng = random.Random(2026)
ROOT = Path(__file__).parent
RAW, TRUTH = ROOT / "data/raw", ROOT / "data/truth"

FIRST_DAY, LAST_DAY = date(2025, 12, 1), date(2026, 11, 30)

# What really happened in the shop. The analysis has to find these on its own.
HELP_BUTTON_BUG = date(2026, 6, 8)  # from here, Arabic phone shoppers struggle to reach checkout
BLANKET_COST_UP = date(2026, 9, 1)  # the supplier raises the price and the shop doesn't
SLOW_DELIVERY_DAYS = 5  # a first order slower than this makes a second one less likely

# id, English name, Arabic name, price, unit cost, how often it's chosen
PRODUCTS = [
    ("teapot", "Glass teapot", "إبريق شاي زجاجي", 24.00, 13.40, 15),
    ("cups", "Coffee cup set", "طقم فناجين قهوة", 18.50, 9.90, 19),
    ("tray", "Wooden tray", "صينية خشبية", 15.00, 8.20, 11),
    ("lamp", "Desk lamp", "مصباح مكتب", 39.00, 22.50, 13),
    ("cushion", "Linen cushion", "وسادة كتان", 12.75, 6.60, 14),
    ("blanket", "Wool blanket", "بطانية صوف", 45.00, 26.50, 17),
    ("candle", "Scented candle", "شمعة معطرة", 9.50, 4.10, 17),
    ("vase", "Clay vase", "مزهرية فخارية", 28.00, 15.80, 6),
]
PRICE = {p[0]: p[3] for p in PRODUCTS}
BLANKET_NEW_COST = 39.50

# city: country code, share of new customers, usual delivery days, the ways people type it
CITIES = {
    "Riyadh": ("966", 24, 6.6, ["Riyadh", "riyadh", "RIYADH ", "Riyad", "الرياض", "الرياض ", "رياض"]),
    "Jeddah": ("966", 15, 3.6, ["Jeddah", "jeddah", "Jedda", "جدة", "جده", " جدة"]),
    "Cairo": ("20", 21, 3.1, ["Cairo", "cairo", "CAIRO", "القاهرة", "القاهره", "قاهرة"]),
    "Alexandria": ("20", 9, 3.9, ["Alexandria", "alexandria", "Alex", "الإسكندرية", "الاسكندرية", "اسكندرية"]),
    "Amman": ("962", 18, 2.2, ["Amman", "amman", "Aman", "عمان", "عمّان", "عمان "]),
    "Dubai": ("971", 13, 2.9, ["Dubai", "dubai", "DUBAI", "دبي", "دبى"]),
}
# share of visits, visit to cart, cart to checkout, checkout to order
GROUPS = {
    ("ar", "phone"): (0.41, 0.086, 0.61, 0.74),
    ("ar", "desktop"): (0.16, 0.094, 0.66, 0.78),
    ("en", "phone"): (0.24, 0.085, 0.62, 0.75),
    ("en", "desktop"): (0.19, 0.096, 0.67, 0.79),
}
STATUS = {
    "delivered": ["delivered", "Delivered", "تم التوصيل"],
    "cancelled": ["cancelled", "Canceled", "ملغي"],
    "returned": ["returned", "Returned", "مرتجع"],
}
ARABIC_DIGITS = str.maketrans("0123456789.", "٠١٢٣٤٥٦٧٨٩٫")


def binomial(n, p):
    return sum(rng.random() < p for _ in range(n))


def busyness(day):
    """How busy a day is compared with a normal one."""
    level = 1 + 0.12 * (day - FIRST_DAY).days / 365
    if date(2026, 2, 18) <= day <= date(2026, 3, 19):  # Ramadan
        level *= 1.28
    if date(2026, 11, 20) <= day <= date(2026, 11, 30):  # November sale
        level *= 1.55
    if day.month in (7, 8):
        level *= 0.88
    if day.weekday() in (4, 5):  # Friday and Saturday
        level *= 1.12
    return level * rng.gauss(1, 0.05)


def pick_items(day):
    weights = [p[5] * (1.7 if p[0] == "blanket" and day.month in (10, 11, 12, 1, 2) else 1) for p in PRODUCTS]
    count = rng.choices([1, 2, 3], [56, 31, 13])[0]
    chosen = {}
    while len(chosen) < count:
        product = rng.choices(PRODUCTS, weights)[0][0]
        chosen[product] = rng.choices([1, 2, 3], [80, 16, 4])[0]
    return chosen


def write_csv(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def simulate():
    visits, orders, customers = [], [], []
    due = defaultdict(list)  # language -> [(date they come back, customer)]
    day = FIRST_DAY
    while day <= LAST_DAY:
        level = busyness(day)
        for (language, device), (share, to_cart, to_checkout, to_order) in GROUPS.items():
            if (language, device) == ("ar", "phone") and day >= HELP_BUTTON_BUG:
                to_checkout = 0.37
            visited = round(560 * level * share * rng.gauss(1, 0.04))
            carts = binomial(visited, to_cart)
            checkouts = binomial(carts, to_checkout)
            placed = binomial(checkouts, to_order)
            visits.append([day.isoformat(), language, device, visited, carts, checkouts])

            for _ in range(placed):
                ready = [entry for entry in due[language] if entry[0] <= day]
                if ready:
                    entry = min(ready)
                    due[language].remove(entry)
                    customer = customers[entry[1]]
                else:
                    city = rng.choices(list(CITIES), [c[1] for c in CITIES.values()])[0]
                    customer = {"id": len(customers), "city": city, "language": language, "orders": 0}
                    customers.append(customer)
                orders.append(place_order(day, customer, device))
                customer["orders"] += 1

                order = orders[-1]
                chance = 0.30 if order["days"] <= SLOW_DELIVERY_DAYS else 0.13
                if order["status"] == "delivered" and rng.random() < chance:
                    back = day + timedelta(days=order["days"] + rng.randint(6, 62))
                    due[language].append((back, customer["id"]))
        day += timedelta(days=1)
    return visits, orders, customers


def place_order(day, customer, device):
    items = pick_items(day)
    subtotal = round(sum(PRICE[p] * q for p, q in items.items()), 2)
    returning = customer["orders"] > 0
    # WELCOME10 is meant for a first order, but nothing stops people using it again.
    code = "WELCOME10" if rng.random() < (0.46 if returning else 0.31) else ""
    discount = round(subtotal * 0.10 + 1e-9, 2) if code else 0.0
    fee = 0.0 if subtotal >= 50 else 5.0
    hour = rng.choices(range(24), [2, 1, 1, 1, 1, 1, 2, 3, 5, 6, 7, 7, 8, 8, 7, 7, 8, 9, 10, 12, 14, 14, 11, 6])[0]
    usual = CITIES[customer["city"]][2]
    return {
        "placed": datetime(day.year, day.month, day.day, hour, rng.randrange(60), rng.randrange(50)),
        "customer": customer["id"],
        "city": customer["city"],
        "language": customer["language"],
        "device": device,
        "items": items,
        "code": code,
        "discount": discount,
        "fee": fee,
        "total": round(subtotal - discount + fee, 2),
        "status": rng.choices(["delivered", "cancelled", "returned"], [91, 6, 3])[0],
        "days": max(1, round(rng.gauss(usual, 0.32 * usual))),
    }


def messy_phone(customer, digits_arabic):
    """The same number, written differently each time. 70 isn't a mobile prefix in any of these countries."""
    number = f"70{customer:07d}"
    code = CITIES_OF[customer]
    text = rng.choice([f"+{code}{number}", f"00{code}{number}", f"0{number}", f"0{number[:2]} {number[2:5]} {number[5:]}"])
    return text.translate(ARABIC_DIGITS) if digits_arabic else text


CITIES_OF = {}


def export(visits, orders, customers):
    for customer in customers:
        CITIES_OF[customer["id"]] = CITIES[customer["city"]][0]

    rows, truth = [], []
    for order in sorted(orders, key=lambda o: o["placed"]):
        arabic_site = order["language"] == "ar"
        arabic_digits = arabic_site and order["device"] == "phone" and rng.random() < 0.22
        latin = [c for c in CITIES[order["city"]][3] if c.isascii()]
        arabic = [c for c in CITIES[order["city"]][3] if not c.isascii()]
        order["row"] = {
            "phone": messy_phone(order["customer"], arabic_digits),
            "city": rng.choice(arabic if arabic_site and rng.random() < 0.9 else latin),
            "status": rng.choice(STATUS[order["status"]]),
            "arabic_site": arabic_site,
            "arabic_digits": arabic_digits,
        }
        rows.append((order, "real"))
        if rng.random() < 0.024:  # an impatient double-click
            twin = dict(order, placed=order["placed"] + timedelta(seconds=rng.randint(1, 4)))
            rows.append((twin, "duplicate"))

    for _ in range(11):  # the shop's own staff trying things out
        day = FIRST_DAY + timedelta(days=rng.randrange(364))
        items = {"lamp": 20, "blanket": 20} if rng.random() < 0.6 else {"teapot": 10, "cups": 10}
        total = round(sum(PRICE[p] * q for p, q in items.items()), 2)
        rows.append(({
            "placed": datetime(day.year, day.month, day.day, 10, rng.randrange(60), rng.randrange(50)),
            "customer": None, "language": "en", "device": "desktop", "items": items, "code": "",
            "discount": 0.0, "fee": 0.0, "total": total, "status": "delivered", "days": 1,
            "row": {"phone": "0000000000", "city": "Amman", "status": "delivered", "note": rng.choice(["test", "TEST order", "تجربة"]),
                    "arabic_site": False, "arabic_digits": False},
        }, "test"))

    rows.sort(key=lambda pair: pair[0]["placed"])
    order_rows, item_rows = [], []
    for number, (order, kind) in enumerate(rows, start=10001):
        row = order["row"]

        def money(value):
            text = f"{value:.2f}"
            return text.translate(ARABIC_DIGITS) if row["arabic_digits"] else text

        placed = order["placed"].strftime("%d/%m/%Y %H:%M:%S" if row["arabic_site"] else "%Y-%m-%d %H:%M:%S")
        if row["arabic_digits"]:
            placed = placed.translate(ARABIC_DIGITS)
        order_rows.append([
            number, placed, row["phone"], row["city"], order["language"], order["device"], order["code"],
            money(order["discount"]), money(order["fee"]), money(order["total"]), row["status"],
            order["days"] if order["status"] != "cancelled" else "", row.get("note", ""),
        ])
        item_rows += [[number, product, quantity] for product, quantity in order["items"].items()]
        truth.append([number, kind, "" if order["customer"] is None else order["customer"], order.get("city", ""),
                      order["placed"].isoformat(sep=" "), f"{order['total']:.2f}", order["status"]])

    write_csv(RAW / "orders.csv", ["order_id", "placed_at", "phone", "city", "language", "device", "discount_code",
              "discount", "delivery_fee", "total", "status", "delivery_days", "note"], order_rows)
    write_csv(RAW / "order_items.csv", ["order_id", "product_id", "quantity"], item_rows)
    write_csv(RAW / "visits.csv", ["date", "language", "device", "visits", "carts", "checkouts"], visits)
    write_csv(RAW / "products.csv", ["product_id", "name_en", "name_ar", "price"],
              [[p[0], p[1], p[2], f"{p[3]:.2f}"] for p in PRODUCTS])
    write_csv(RAW / "supplier_costs.csv", ["product_id", "valid_from", "unit_cost"],
              [[p[0], FIRST_DAY.isoformat(), f"{p[4]:.2f}"] for p in PRODUCTS]
              + [["blanket", BLANKET_COST_UP.isoformat(), f"{BLANKET_NEW_COST:.2f}"]])
    write_csv(TRUTH / "orders.csv", ["order_id", "kind", "customer", "city", "placed_at", "total", "status"], truth)

    real = [o for o in orders]
    sold = [o for o in real if o["status"] == "delivered"]
    ordered = {o["customer"] for o in real}
    (TRUTH / "answers.json").write_text(json.dumps({
        "orders": len(real),
        "delivered_orders": len(sold),
        "sales": round(math.fsum(o["total"] for o in sold), 2),
        "customers": len(ordered),
        "duplicates": sum(kind == "duplicate" for _, kind in rows),
        "test_orders": sum(kind == "test" for _, kind in rows),
        "help_button_bug": HELP_BUTTON_BUG.isoformat(),
        "blanket_cost_up": BLANKET_COST_UP.isoformat(),
        "slow_delivery_days": SLOW_DELIVERY_DAYS,
    }, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    export(*simulate())
    print("Wrote data/raw and data/truth")
