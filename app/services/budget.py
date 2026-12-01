"""
Budget planner arithmetic — FR-15, FR-16.

Pure functions, no database, so the numbers are easy to test.

Rules:
  * A material shared by several courses is counted once.
  * Retail total sums the retail price of every required material.
  * A material with no known retail price is excluded from the total
    and reported in `unpriced`, rather than being counted as $0.
"""

from decimal import Decimal

CENT = Decimal("0.01")


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT)


def calculate_budget(materials: list[dict]) -> dict:
    """
    materials: rows with material_id, title, retail_price (Decimal|None),
               transferable, course_number.
    """
    seen: dict[int, dict] = {}
    for m in materials:
        entry = seen.setdefault(m["material_id"], {**m, "courses": []})
        if m["course_number"] not in entry["courses"]:
            entry["courses"].append(m["course_number"])

    lines, unpriced = [], []
    retail_total = Decimal("0")

    for material_id, m in seen.items():
        retail = m["retail_price"]
        if retail is None:
            unpriced.append(
                {"material_id": material_id, "title": m["title"], "courses": m["courses"]}
            )
            continue

        retail_total += retail
        lines.append(
            {
                "material_id": material_id,
                "title": m["title"],
                "courses": m["courses"],
                "retail_price": _money(retail),
            }
        )

    return {
        "lines": lines,
        "unpriced": unpriced,
        "retail_total": _money(retail_total),
    }
