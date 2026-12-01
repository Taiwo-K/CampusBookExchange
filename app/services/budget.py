"""
Budget planner arithmetic — FR-15, FR-16, FR-17.

Pure functions, no database, so the numbers are easy to test.

Rules:
  * A material shared by several courses is counted once.
  * Retail total sums the retail price of every required material.
  * Listing total prices each material at the cheapest active listing
    (a free listing counts as $0.00). A material with no listing, or one
    that is non-transferable (access codes, FR-17), is priced at retail
    so the total is what the student would actually have to spend.
  * A material with no known retail price is excluded from both totals
    and reported in `unpriced`, rather than being counted as $0.
"""

from decimal import Decimal

CENT = Decimal("0.01")


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT)


def calculate_budget(materials: list[dict], listing_prices: dict) -> dict:
    """
    materials: rows with material_id, title, retail_price (Decimal|None),
               transferable, course_number.
    listing_prices: {material_id: [price, ...]} for active sale/free listings.
    """
    seen: dict[int, dict] = {}
    for m in materials:
        entry = seen.setdefault(m["material_id"], {**m, "courses": []})
        if m["course_number"] not in entry["courses"]:
            entry["courses"].append(m["course_number"])

    lines, unpriced = [], []
    retail_total = listing_total = Decimal("0")

    for material_id, m in seen.items():
        retail = m["retail_price"]
        non_transferable = not m["transferable"]
        if retail is None:
            unpriced.append(
                {"material_id": material_id, "title": m["title"], "courses": m["courses"]}
            )
            continue

        prices = listing_prices.get(material_id) or []
        if prices and not non_transferable:
            estimate, source = min(prices), "listing"
        else:
            estimate, source = retail, "retail"

        retail_total += retail
        listing_total += estimate
        lines.append(
            {
                "material_id": material_id,
                "title": m["title"],
                "courses": m["courses"],
                "retail_price": _money(retail),
                "estimated_price": _money(estimate),
                "source": source,
                "non_transferable": non_transferable,
            }
        )

    return {
        "lines": lines,
        "unpriced": unpriced,
        "retail_total": _money(retail_total),
        "listing_total": _money(listing_total),
        "savings": _money(retail_total - listing_total),
    }
