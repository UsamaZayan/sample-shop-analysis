"""Compares the cleaned data and the findings with what really happened (data/truth/)."""
import json
import sqlite3
import sys
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parent
load = lambda path: json.loads((ROOT / path).read_text(encoding="utf-8"))
answers, log, found = load("data/truth/answers.json"), load("data/cleaning.json"), load("data/findings.json")

truth = pd.read_csv(ROOT / "data/truth/orders.csv", encoding="utf-8-sig")
real = truth[truth["kind"] == "real"].set_index("order_id")
with sqlite3.connect(ROOT / "data/shop.db") as db:
    clean = pd.read_sql("SELECT * FROM orders", db).set_index("order_id")
db.close()

both = real.join(clean, how="inner", lsuffix="_true")
pairs = both.groupby("customer_true")["customer"].nunique(), both.groupby("customer")["customer_true"].nunique()
days_off = abs((date.fromisoformat(found["checkout"]["day"]) - date.fromisoformat(answers["help_button_bug"])).days)

checks = {
    "The right orders were kept": set(real.index) == set(clean.index),
    "Every date is right": (both["placed_at_true"] == both["placed_at"]).all(),
    "Every city is right": (both["city_true"] == both["city"]).all(),
    "Every total is right": ((both["total_true"] - both["total"]).abs() < 0.005).all(),
    "Every status is right": (both["status_true"] == both["status"]).all(),
    "Every customer is one person": (pairs[0] == 1).all() and (pairs[1] == 1).all(),
    "Sales match to the cent": abs(log["sales"] - answers["sales"]) < 0.005,
    "Double-click copies all found": log["duplicate_rows"] == answers["duplicates"],
    "Staff test orders all found": log["test_rows"] == answers["test_orders"],
    f"Checkout drop dated within a week ({days_off} days off)": found["checkout"]["group"] == "ar phone" and days_off <= 7,
    "Supplier price change found": (found["profit"]["product"], found["profit"]["since"]) == ("blanket", answers["blanket_cost_up"]),
    "Slow delivery limit found": (found["delivery"]["city"], found["delivery"]["limit_days"]) == ("Riyadh", answers["slow_delivery_days"]),
}
for name, passed in checks.items():
    print("ok  " if passed else "FAIL", name)
sys.exit(0 if all(checks.values()) else 1)
