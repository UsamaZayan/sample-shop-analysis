"""Cleans data/raw/ into a database, data/shop.db, and counts every change it makes."""
import json
import re
import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parent
RAW = ROOT / "data/raw"

WESTERN_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٫", "0123456789.")
CITY = {
    "riyadh": "Riyadh", "riyad": "Riyadh", "الرياض": "Riyadh", "رياض": "Riyadh",
    "jeddah": "Jeddah", "jedda": "Jeddah", "جده": "Jeddah",
    "cairo": "Cairo", "القاهره": "Cairo", "قاهره": "Cairo",
    "alexandria": "Alexandria", "alex": "Alexandria", "الاسكندريه": "Alexandria", "اسكندريه": "Alexandria",
    "amman": "Amman", "aman": "Amman", "عمان": "Amman",
    "dubai": "Dubai", "دبي": "Dubai",
}
COUNTRY_CODE = {"Riyadh": "966", "Jeddah": "966", "Cairo": "20", "Alexandria": "20", "Amman": "962", "Dubai": "971"}
STATUS = {
    "delivered": "delivered", "تم التوصيل": "delivered",
    "cancelled": "cancelled", "canceled": "cancelled", "ملغي": "cancelled",
    "returned": "returned", "مرتجع": "returned",
}
MONEY = ["discount", "delivery_fee", "total"]


def plain_arabic(text):
    """People type ا for أ إ آ, ه for ة and ي for ى, and leave the vowel marks out."""
    text = re.sub("[\u064b-\u0652]", "", text.strip().lower())
    return re.sub("[أإآ]", "ا", text).replace("ة", "ه").replace("ى", "ي")


def one_phone_number(phone, city):
    """+962 70…, 00962 70… and 070… are the same number."""
    digits = re.sub(r"\D", "", phone)
    code = COUNTRY_CODE[city]
    for prefix in ("00" + code, code, "0"):
        if digits.startswith(prefix):
            return f"+{code}{digits[len(prefix):]}"
    raise ValueError(f"Phone number not understood: {phone}")


def lookup(values, table, what):
    """Refuses to guess: a spelling that isn't in the table stops the run."""
    found = values.map(table)
    if found.isna().any():
        raise ValueError(f"Unknown {what}: {sorted(values[found.isna()].unique())}")
    return found


def clean():
    raw = pd.read_csv(RAW / "orders.csv", dtype=str, keep_default_na=False, encoding="utf-8-sig")
    items = pd.read_csv(RAW / "order_items.csv", encoding="utf-8-sig")
    orders, log = raw.copy(), {"raw_rows": len(raw)}

    # What the total column adds up to if the file is opened and summed as it is.
    as_number = pd.to_numeric(raw["total"], errors="coerce")
    log["sum_as_exported"] = round(float(as_number.sum()), 2)
    log["phones_as_exported"] = int(raw["phone"].nunique())
    log["cities_as_exported"] = int(raw["city"].nunique())

    arabic_amounts = as_number.isna()
    log["arabic_number_rows"] = int(arabic_amounts.sum())
    for column in ["placed_at", "phone", *MONEY]:
        orders[column] = orders[column].str.translate(WESTERN_DIGITS)
    for column in MONEY:
        orders[column] = orders[column].astype(float)
    log["arabic_number_amount"] = round(float(orders.loc[arabic_amounts, "total"].sum()), 2)

    day_first = orders["placed_at"].str.match(r"\d\d/")
    log["day_first_dates"] = int(day_first.sum())
    placed = pd.to_datetime(orders["placed_at"].where(~day_first), format="%Y-%m-%d %H:%M:%S")
    orders["placed_at"] = placed.fillna(pd.to_datetime(orders["placed_at"].where(day_first), format="%d/%m/%Y %H:%M:%S"))
    # Read month first, a date like 05/03 lands in the wrong month without any error.
    log["dates_that_would_swap"] = int((day_first & (orders["placed_at"].dt.day <= 12)
                                        & (orders["placed_at"].dt.day != orders["placed_at"].dt.month)).sum())

    orders["city"] = lookup(orders["city"].map(plain_arabic), CITY, "city")
    orders["status"] = lookup(orders["status"].str.strip().str.lower(), STATUS, "status")

    is_test = orders["note"].str.contains(r"test|تجربة", case=False)
    log["test_rows"], log["test_amount"] = int(is_test.sum()), round(float(orders.loc[is_test, "total"].sum()), 2)
    orders = orders[~is_test].copy()

    orders["customer"] = [one_phone_number(p, c) for p, c in zip(orders["phone"], orders["city"])]

    # The same customer sending the same basket twice within five seconds is a double-click.
    basket = items.sort_values("product_id").groupby("order_id")[["product_id", "quantity"]].apply(
        lambda rows: ",".join(f"{p}x{q}" for p, q in rows.itertuples(index=False)))
    orders["basket"] = orders["order_id"].astype(int).map(basket)
    orders = orders.sort_values(["customer", "placed_at"])
    before = orders.groupby(["customer", "basket"])["placed_at"].shift()
    is_twin = (orders["placed_at"] - before).dt.total_seconds() <= 5
    log["duplicate_rows"], log["duplicate_amount"] = int(is_twin.sum()), round(float(orders.loc[is_twin, "total"].sum()), 2)
    orders = orders[~is_twin]

    unsold = orders["status"] != "delivered"
    log["unsold_rows"], log["unsold_amount"] = int(unsold.sum()), round(float(orders.loc[unsold, "total"].sum()), 2)
    log["orders"] = len(orders)
    log["delivered_orders"] = int((~unsold).sum())
    log["sales"] = round(float(orders.loc[~unsold, "total"].sum()), 2)
    log["customers"] = int(orders["customer"].nunique())

    # Every dollar between the export and the real figure has a reason.
    bridge = (log["sum_as_exported"] + log["arabic_number_amount"] - log["test_amount"]
              - log["duplicate_amount"] - log["unsold_amount"])
    if abs(bridge - log["sales"]) > 0.01:
        raise ValueError(f"The changes don't add up: {bridge:.2f} against {log['sales']:.2f}")

    orders["order_id"] = orders["order_id"].astype(int)
    orders["day"] = orders["placed_at"].dt.strftime("%Y-%m-%d")
    orders["placed_at"] = orders["placed_at"].dt.strftime("%Y-%m-%d %H:%M:%S")
    orders["delivery_days"] = pd.to_numeric(orders["delivery_days"])
    orders = orders.sort_values("placed_at")

    database = ROOT / "data/shop.db"
    database.unlink(missing_ok=True)
    with sqlite3.connect(database) as db:
        orders[["order_id", "customer", "placed_at", "day", "city", "language", "device", "discount_code", *MONEY,
                "status", "delivery_days"]].to_sql("orders", db, index=False)
        items[items["order_id"].isin(orders["order_id"])].to_sql("order_items", db, index=False)
        for name in ("visits", "products", "supplier_costs"):
            pd.read_csv(RAW / f"{name}.csv", encoding="utf-8-sig").to_sql(name, db, index=False)
    db.close()
    (ROOT / "data/cleaning.json").write_text(json.dumps(log, indent=2) + "\n", encoding="utf-8")
    return log


if __name__ == "__main__":
    print(json.dumps(clean(), indent=2))
