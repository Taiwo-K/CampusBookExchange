"""
Budget planner — FR-14 to FR-17.

Shows what the signed-in student's required course materials cost at
retail.
"""

from flask import Blueprint, render_template, request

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


@bp.get("/budget")
@require_verified
def budget():
    user_id = current_user_id()
    term = request.args.get("term", "").strip()

    courses = db.query_all(COURSES_SQL, (user_id, term, term))
    materials = db.query_all(MATERIALS_SQL, (user_id, term, term)) if courses else []

    result = calculate_budget(materials)

    # A course with no materials on file is "unknown": shown, but left out
    # of the total instead of being counted as $0.
    with_materials = {m["course_number"] for m in materials}
    unknown_courses = [c for c in courses if c["course_number"] not in with_materials]

    return render_template(
        "budget.html",
        term=term,
        courses=courses,
        unknown_courses=unknown_courses,
        **result,
    )
