"""
Budget planner — FR-14 to FR-17.

Shows what the signed-in student's required course materials cost at
retail, and what they would cost from active CampusBookExchange listings.
"""

from collections import defaultdict

from flask import Blueprint, flash, redirect, render_template, request, url_for


from app import db
from app.auth import current_user_id, require_verified
from app.services.budget import calculate_budget

bp = Blueprint("budget", __name__)

COURSES_SQL = """
    SELECT DISTINCT c.id AS course_id, c.course_number, c.title
      FROM user_courses uc
      JOIN courses c ON c.id = uc.course_id
     WHERE uc.user_id = %s
       AND (%s = '' OR uc.term = %s)
     ORDER BY c.course_number
"""

MATERIALS_SQL = """
    SELECT m.id AS material_id, m.title, m.retail_price, m.transferable,
           c.course_number
      FROM user_courses uc
      JOIN courses c           ON c.id = uc.course_id
      JOIN course_materials cm ON cm.course_id = c.id AND cm.required
      JOIN materials m         ON m.id = cm.material_id
     WHERE uc.user_id = %s
       AND (%s = '' OR uc.term = %s)
     ORDER BY c.course_number, m.title
"""

# Sale listings at their asking price, giveaways at $0. Trades have no
# cash price, so they never count as a cheaper option.
LISTINGS_SQL = """
    SELECT material_id,
           CASE WHEN listing_type = 'giveaway' THEN 0 ELSE price END AS price
      FROM listings
     WHERE status = 'active'
       AND listing_type IN ('sale', 'giveaway')
       AND material_id = ANY(%s)
"""


@bp.get("/budget")
@require_verified
def budget():
    user_id = current_user_id()
    term = request.args.get("term", "").strip()

    courses = db.query_all(COURSES_SQL, (user_id, term, term))
    materials = db.query_all(MATERIALS_SQL, (user_id, term, term)) if courses else []

    listing_prices = defaultdict(list)
    if materials:
        ids = sorted({m["material_id"] for m in materials})
        for row in db.query_all(LISTINGS_SQL, (ids,)):
            if row["price"] is not None:
                listing_prices[row["material_id"]].append(row["price"])

    result = calculate_budget(materials, listing_prices)

    # A course with no materials on file is "unknown": shown, but left out
    # of the totals instead of being counted as $0.
    with_materials = {m["course_number"] for m in materials}
    unknown_courses = [c for c in courses if c["course_number"] not in with_materials]

    return render_template(
        "budget.html",
        term=term,
        courses=courses,
        catalog_courses=db.query_all(
            "SELECT id, course_number, title FROM courses ORDER BY course_number, id"
        ),
        unknown_courses=unknown_courses,
        **result,
    )


@bp.post("/budget/courses")
@require_verified
def add_course():
    course_id = request.form.get("course_id", type=int)
    term = request.form.get("term", "").strip()

    if course_id is None or not 0 < course_id < 2**63 or not 1 <= len(term) <= 20:
        flash("Choose a course and enter a term of 1 to 20 characters.", "error")
        return redirect(url_for("budget.budget"))

    if db.query_one("SELECT id FROM courses WHERE id = %s", (course_id,)) is None:
        flash("Choose a course from the catalog.", "error")
        return redirect(url_for("budget.budget"))

    saved = db.execute(
        """
        INSERT INTO user_courses (user_id, course_id, term)
        VALUES (%s, %s, %s)
        ON CONFLICT (user_id, course_id, term) DO NOTHING
        RETURNING id
        """,
        (current_user_id(), course_id, term),
    )
    if saved is None:
        flash("That course is already in your planner for this term.", "ok")
    else:
        flash("Course added to your planner.", "ok")

    return redirect(url_for("budget.budget", term=term))
