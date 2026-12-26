"""Runs the queries in queries/ on the clean database and works out the findings."""
import json
import math
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parent


def query(db, name):
    return pd.read_sql((ROOT / f"queries/{name}.sql").read_text(encoding="utf-8"), db)


def day_it_changed(days):
    """The day that best splits a daily rate into a 'before' and an 'after' (highest likelihood)."""
    carts, checkouts = days["carts"].to_numpy(), days["checkouts"].to_numpy()

    def fit(n, k):
        rate = k.sum() / n.sum()
        return k.sum() * math.log(rate) + (n.sum() - k.sum()) * math.log(1 - rate)

    splits = range(28, len(days) - 28)
    best = max(splits, key=lambda i: fit(carts[:i], checkouts[:i]) + fit(carts[i:], checkouts[i:]))
    return days.index[best]


def lost_at_checkout(funnel):
    """Finds the group whose cart-to-checkout rate changed most, and what the change cost."""
    funnel["group"] = funnel["language"] + " " + funnel["device"]
    changes = {}
    for group, rows in funnel.groupby("group"):
        days = rows.set_index("day")
        day = day_it_changed(days)
        rate = lambda part: part["checkouts"].sum() / part["carts"].sum()
        changes[group] = (rate(days[days.index >= day]) - rate(days[days.index < day]), day)
    group = min(changes, key=lambda g: changes[g][0])
    day = changes[group][1]

    ours, others = funnel[funnel["group"] == group], funnel[funnel["group"] != group]

    def estimate(ours_before, ours_after, others_before, others_after):
        rate = lambda part: part["checkouts"].sum() / part["carts"].sum()
        # What the rate would have been if this group had moved the way everyone else did.
        expected = rate(ours_before) * rate(others_after) / rate(others_before)
        missing = ours_after["carts"].sum() * expected - ours_after["checkouts"].sum()
        per_checkout = ours_after[["orders", "delivered", "sales"]].sum() / ours_after["checkouts"].sum()
        return missing * per_checkout["delivered"], missing * per_checkout["sales"]

    parts = [ours[ours["day"] < day], ours[ours["day"] >= day], others[others["day"] < day], others[others["day"] >= day]]
    orders, sales = estimate(*parts)
    rng = np.random.default_rng(1)

    def resample(part):  # whole weeks, so busy and quiet days stay together
        weeks = {week: rows for week, rows in part.groupby("week")}
        return pd.concat([weeks[w] for w in rng.choice(list(weeks), len(weeks))])

    runs = [estimate(*map(resample, parts))[1] for _ in range(1000)]
    low, high = np.percentile(runs, [2.5, 97.5])

    weekly = lambda part: part.groupby("week")[["carts", "checkouts"]].sum()
    lines = pd.DataFrame({"ours": weekly(ours).eval("checkouts / carts"), "others": weekly(others).eval("checkouts / carts")})
    full_weeks = funnel.groupby("week")["day"].nunique() == 7
    rate = lambda part: float(part["checkouts"].sum() / part["carts"].sum())
    return {
        "group": group, "day": day,
        "before": rate(parts[0]), "after": rate(parts[1]),
        "others_before": rate(parts[2]), "others_after": rate(parts[3]),
        "weeks_since": round(len(parts[1]) / 7), "lost_orders": orders, "lost_sales": sales,
        "lost_sales_low": low, "lost_sales_high": high,
        "steps": [[step, *(float(part[to].sum() / part[start].sum()) for part in parts[:2])] for step, start, to in (
            ("Visits that fill a cart", "visits", "carts"), ("Carts that reach checkout", "carts", "checkouts"),
            ("Checkouts that become orders", "checkouts", "orders"))],
        "weekly": [{"week": w, "ours": r.ours, "others": r.others} for w, r in lines[full_weeks].iterrows()],
    }


def shrinking_profit(products, costs, prices):
    """Finds the product whose profit per unit fell most after a supplier price change."""
    changed = costs[costs.duplicated("product_id", keep="first")]
    new = changed.sort_values("valid_from").iloc[-1]
    product, since = new["product_id"], new["valid_from"]
    old_cost = costs[(costs["product_id"] == product) & (costs["valid_from"] < since)]["unit_cost"].iloc[-1]
    price = float(prices.set_index("product_id")["price"][product])
    months = products[products["product_id"] == product]
    after = months[months["month"] >= since[:7]]
    totals = products.groupby("name_en")["sales"].sum().sort_values(ascending=False)
    return {
        "product": product, "name": months["name_en"].iloc[0], "since": since, "price": price,
        "old_cost": float(old_cost), "new_cost": float(new["unit_cost"]),
        "rank_by_sales": int(list(totals.index).index(months["name_en"].iloc[0]) + 1),
        "sales": float(months["sales"].sum()), "units_since": int(after["units"].sum()),
        "profit_lost": float(after["units"].sum() * (new["unit_cost"] - old_cost)),
        "monthly": months[["month", "units", "sales", "profit"]].to_dict("records"),
    }


def share_with_range(came_back):
    """A share and its 95% range (Wilson)."""
    n, p, z = len(came_back), came_back.mean(), 1.96
    middle = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return {"customers": n, "share": float(p), "low": middle - half, "high": middle + half}


def slow_city(second):
    """Finds the city with the fewest second orders, then checks if slow delivery explains it."""
    cities = [{"city": city, "days": float(rows["delivery_days"].median()), **share_with_range(rows["came_back"])}
              for city, rows in second.groupby("city")]
    cities.sort(key=lambda c: -c["share"])
    worst = cities[-1]["city"]

    def split_quality(limit):
        parts = [second[second["delivery_days"] <= limit]["came_back"], second[second["delivery_days"] > limit]["came_back"]]
        return sum(p.sum() * math.log(p.mean()) + (len(p) - p.sum()) * math.log(1 - p.mean()) for p in parts)

    limit = max(range(2, 9), key=split_quality)
    here, rest = second[second["city"] == worst], second[second["city"] != worst]
    fast, slow = here[here["delivery_days"] <= limit]["came_back"], here[here["delivery_days"] > limit]["came_back"]
    return {
        "city": worst, "limit_days": limit, "cities": cities,
        "rest": share_with_range(rest["came_back"]),
        "fast": share_with_range(fast), "slow": share_with_range(slow),
        "late_share": len(slow) / len(here),
        "missing_customers": len(slow) * (fast.mean() - slow.mean()),
    }


def analyse():
    cleaning = json.loads((ROOT / "data/cleaning.json").read_text(encoding="utf-8"))
    with sqlite3.connect(ROOT / "data/shop.db") as db:
        welcome = query(db, "welcome_code").set_index("who")
        findings = {
            "cleaning": cleaning,
            "months": query(db, "monthly_sales").to_dict("records"),
            "checkout": lost_at_checkout(query(db, "funnel")),
            "profit": shrinking_profit(query(db, "product_profit"), pd.read_sql("SELECT * FROM supplier_costs", db),
                                       pd.read_sql("SELECT * FROM products", db)),
            "delivery": slow_city(query(db, "second_orders")),
            "welcome": {
                "first": float(welcome.loc["First order", "discount_given"]),
                "later": float(welcome.loc["Later order", "discount_given"]),
                "first_orders": int(welcome.loc["First order", "with_code"]),
                "all_first_orders": int(welcome.loc["First order", "orders"]),
                "later_orders": int(welcome.loc["Later order", "with_code"]),
                "all_later_orders": int(welcome.loc["Later order", "orders"]),
            },
        }
    db.close()
    (ROOT / "data/findings.json").write_text(json.dumps(findings, indent=2, default=float) + "\n", encoding="utf-8")
    return findings


if __name__ == "__main__":
    found = analyse()
    for part in ("checkout", "profit", "delivery", "welcome"):
        print(part, json.dumps({k: v for k, v in found[part].items() if k not in ("weekly", "monthly")}, indent=1, default=float))
