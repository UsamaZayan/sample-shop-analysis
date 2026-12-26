"""Writes report/index.html from data/findings.json. Every number in it comes from there."""
import json
from datetime import date
from html import escape
from pathlib import Path

ROOT = Path(__file__).parent
TESTS_REPORT = "https://usamazayan.github.io/sample-shop-tests/report/"
CITY_NAMES = {"ar phone": "Arabic phone"}

money = lambda value: f"${value:,.0f}"
cents = lambda value: f"${value:,.2f}"
about = lambda value, step=1000: f"${round(value / step) * step:,.0f}"
percent = lambda share: f"{share * 100:.0f}%"
long_date = lambda iso: f"{date.fromisoformat(iso).day} {date.fromisoformat(iso):%B}"
month_name = lambda iso, style="%b %Y": f"{date.fromisoformat(iso + '-01'):{style}}"


def table(head, rows, caption):
    cells = lambda row: f"<th scope=row>{escape(row[0])}</th>" + "".join(f"<td>{escape(str(c))}</td>" for c in row[1:])
    return (f"<details><summary>See the numbers</summary><table class=data><caption>{escape(caption)}</caption><thead><tr>"
            + "".join(f"<th scope=col>{escape(h)}</th>" for h in head) + "</tr></thead><tbody>"
            + "".join(f"<tr>{cells(row)}</tr>" for row in rows) + "</tbody></table></details>")


def bars(rows, most):
    """rows: (label, small text, share 0..1, highlighted)"""
    return "<div class=bars>" + "".join(
        f"<div class='bar{' on' if on else ''}'><span>{escape(label)}<small>{escape(small)}</small></span>"
        f"<i><b style='width:{share / most * 100:.1f}%'></b></i><strong>{percent(share)}</strong></div>"
        for label, small, share, on in rows) + "</div>"


def article(number, title, amount, amount_note, chart, points):
    return f"""<article>
<div class=say><h3>{title}</h3><p class=amount><strong>{amount}</strong> {amount_note}</p>
<dl>{''.join(f'<dt>{name}</dt><dd>{text}</dd>' for name, text in points)}</dl></div>
<div class=show>{chart}</div>
</article>"""


def build(found):
    log, checkout, profit = found["cleaning"], found["checkout"], found["profit"]
    delivery, welcome, months = found["delivery"], found["welcome"], found["months"]
    group = CITY_NAMES[checkout["group"]]
    since = long_date(checkout["day"])
    unit_before, unit_after = profit["price"] - profit["old_cost"], profit["price"] - profit["new_cost"]
    average = log["sales"] / log["delivered_orders"]
    best, worst = max(months, key=lambda m: m["sales"]), min(months, key=lambda m: m["sales"])
    slow, fast = delivery["slow"], delivery["fast"]
    first_month, last_month = profit["monthly"][-4], profit["monthly"][-1]

    first = article(1, f"Fix the cart on {group.replace('Arabic phone', 'Arabic phones')}", f"About {about(checkout['lost_sales'])}",
        f"in lost sales since {since}, or {round(checkout['lost_orders'], -1):.0f} orders",
        "<h4>Carts that reach checkout</h4>" + bars([
            (f"{group}, before", f"until {since}", checkout["before"], False),
            (f"{group}, after", f"from {since}", checkout["after"], True),
            ("Everyone else, before", "same dates", checkout["others_before"], False),
            ("Everyone else, after", "same dates", checkout["others_after"], False)], 0.8)
        + f"<table class='data steps'><thead><tr><th scope=col>{group}, each step</th><th scope=col>Before</th><th scope=col>After</th></tr></thead><tbody>"
        + "".join(f"<tr><th scope=row>{step}</th><td>{percent(old)}</td><td>{percent(new)}</td></tr>" for step, old, new in checkout["steps"]) + "</tbody></table>",
        [("What happened", f"{group} shoppers fill their carts as often as before, but far fewer get from the cart to checkout. Nobody else is affected."),
         ("What to do", f"Look at what changed on the cart page around {since}. The <a href='{TESTS_REPORT}'>test report for the same shop</a> shows a likely cause: the Help button covers Checkout on Arabic phones."),
         ("How sure", f"Very sure about the drop. The lost sales are an estimate, between {about(checkout['lost_sales_low'])} and {about(checkout['lost_sales_high'])}. It assumes this group would have kept pace with everyone else.")])

    second = article(2, f"Raise the price of the {profit['name'].lower()}", money(profit["profit_lost"]),
        f"less profit in 3 months, on {profit['units_since']:,} sold",
        "<h4>Wool blanket, each month</h4><p class=key><span class=on>Profit</span><span>Sales</span></p><div class=chart id=blanket></div>"
        + table(["Month", "Sold", "Sales", "Profit"], [[month_name(m["month"]), f"{m['units']:,}", money(m["sales"]), money(m["profit"])] for m in profit["monthly"]], "Wool blanket by month"),
        [("What happened", f"It’s the best-selling product by value. In September the supplier’s price went from {cents(profit['old_cost'])} to {cents(profit['new_cost'])}, and the shop still sells it for {cents(profit['price'])}. Each blanket now earns {cents(unit_after)} instead of {cents(unit_before)}."),
         ("What to do", f"Ask the supplier for a better price, or try a higher one. At {money(profit['new_cost'] + unit_before)} it would earn what it used to, but fewer people may buy it, so go up in steps."),
         ("How sure", "Certain. This is arithmetic from the supplier’s prices, before discounts and delivery costs.")])

    third = article(3, f"Deliver faster in {delivery['city']}", f"About {round(delivery['missing_customers'], -1):.0f} customers",
        "might have come back with faster delivery",
        "<h4>New customers who order again within 90 days</h4>"
        + bars([(c["city"], f"usually {c['days']:.0f} days to deliver", c["share"], c["city"] == delivery["city"]) for c in delivery["cities"]], 0.42)
        + table(["City", "New customers", "Came back", "95% range"], [[c["city"], f"{c['customers']:,}", percent(c["share"]), f"{percent(c['low'])} to {percent(c['high'])}"] for c in delivery["cities"]], "Second orders by city"),
        [("What happened", f"{delivery['city']} brings the most new customers and the fewest second orders. {percent(delivery['late_share'])} of first orders there take more than {delivery['limit_days']} days."),
         ("What to do", f"Try a faster courier in {delivery['city']} for two months and compare second orders."),
         ("How sure", f"Fairly sure. Inside {delivery['city']}, {percent(fast['share'])} came back after a delivery of {delivery['limit_days']} days or less, about the same as other cities, and {percent(slow['share'])} after a slower one. That’s a strong link, but only the trial can prove the cause.")])

    total_given = welcome["first"] + welcome["later"]
    fourth = article(4, "Keep the welcome code for first orders", money(welcome["later"]),
        "given to people who had already ordered",
        "<h4>Where the WELCOME10 discounts went</h4><p class=key><span>First orders</span><span class=on>Later orders</span></p>"
        f"<div class=split><b style='flex:{welcome['first']:.0f}'>{money(welcome['first'])}</b><b class=on style='flex:{welcome['later']:.0f}'>{money(welcome['later'])}</b></div>"
        "<h4 class=next>Orders that used the code</h4>" + bars([
            ("First orders", f"{welcome['first_orders']:,} of {welcome['all_first_orders']:,}", welcome["first_orders"] / welcome["all_first_orders"], False),
            ("Later orders", f"{welcome['later_orders']:,} of {welcome['all_later_orders']:,}", welcome["later_orders"] / welcome["all_later_orders"], True)], 0.55),
        [("What happened", f"The code is meant for new customers, but it works every time. It was used on {welcome['later_orders']} of {welcome['all_later_orders']:,} later orders, which took {percent(welcome['later'] / total_given)} of all the discounts."),
         ("What to do", "Limit the code to one use per phone number."),
         ("How sure", "Certain about the amount. Some of those customers may not have ordered without it, so the saving will be smaller.")])

    fixes = [
        ("Amounts written ٣٩٫٠٠ were skipped", "A spreadsheet reads Arabic digits as text and leaves them out.", log["arabic_number_rows"], log["arabic_number_amount"]),
        ("Double-clicks counted twice", "Same customer, same basket, within five seconds.", log["duplicate_rows"], -log["duplicate_amount"]),
        ("Staff test orders", "Marked “test” or “تجربة” in the notes.", log["test_rows"], -log["test_amount"]),
        ("Cancelled and returned orders", "Written six different ways in two languages.", log["unsold_rows"], -log["unsold_amount"]),
    ]
    signed = lambda value: ("+" if value > 0 else "−") + money(abs(value))
    fix_rows = "".join(f"<tr><th scope=row>{name}<small>{why}</small></th><td>{rows:,}</td><td>{signed(change)}</td></tr>" for name, why, rows, change in fixes)

    data = json.dumps({
        "weeks": [{"label": long_date(w["week"]), "month": f"{date.fromisoformat(w['week']):%b}", "ours": round(w["ours"] * 100, 1), "others": round(w["others"] * 100, 1), "after": w["week"] >= checkout["day"]} for w in checkout["weekly"]],
        "months": [{"label": month_name(m["month"], "%B %Y"), "month": month_name(m["month"], "%b"), "sales": m["sales"], "orders": m["orders"]} for m in months],
        "blanket": [{"label": month_name(m["month"], "%B %Y"), "month": month_name(m["month"], "%b"), "sales": m["sales"], "profit": m["profit"]} for m in profit["monthly"]],
    })
    page = (ROOT / "report/template.html").read_text(encoding="utf-8")
    parts = {
        "GROUP": group, "BEFORE": percent(checkout["before"]), "AFTER": percent(checkout["after"]),
        "LOST": about(checkout["lost_sales"]), "WEEKS": str(checkout["weeks_since"]), "SINCE": since,
        "WEEK_TABLE": table(["Week of", group, "Everyone else"], [[long_date(w["week"]), percent(w["ours"]), percent(w["others"])] for w in checkout["weekly"]], "Carts that reach checkout, by week"),
        "SALES": money(log["sales"]), "ORDERS": f"{log['delivered_orders']:,}", "CUSTOMERS": f"{log['customers']:,}", "AVERAGE": cents(average),
        "BEST": f"{month_name(best['month'], '%B')} was the best month, with {money(best['sales'])}. {month_name(worst['month'], '%B')} was the slowest, with {money(worst['sales'])}.",
        "MONTH_TABLE": table(["Month", "Orders", "Sales"], [[month_name(m["month"]), f"{m['orders']:,}", money(m["sales"])] for m in months], "Delivered orders and sales by month"),
        "ARTICLES": first + second + third + fourth,
        "EXPORTED": money(log["sum_as_exported"]), "FIXES": fix_rows,
        "OVER": money(log["sum_as_exported"] - log["sales"]),
        "COST_MONTH": month_name(profit["since"][:7], "%B %Y"), "SWAPS": f"{log['dates_that_would_swap']:,}", "CITIES": str(log["cities_as_exported"]),
        "PHONES": f"{log['phones_as_exported']:,}", "RAW": f"{log['raw_rows']:,}", "DATA": data,
    }
    for name, value in parts.items():
        page = page.replace("{{" + name + "}}", value)
    if "{{" in page:
        raise ValueError("The template has a placeholder with no value")
    (ROOT / "report/index.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    build(json.loads((ROOT / "data/findings.json").read_text(encoding="utf-8")))
    print("Wrote report/index.html")
