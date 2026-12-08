
from flask import Blueprint, jsonify, request

from app import db
from app.auth import current_user_id, require_verified

watchlist_bp = Blueprint("watchlist", __name__)


@watchlist_bp.route("/watchlist", methods=["GET"])
@require_verified
def get_watchlist():
    items = db.query_all(
        "SELECT material_id FROM watchlists WHERE user_id = %s ORDER BY id",
        (current_user_id(),),
    )
    return jsonify({"message": "Watchlist feature is working", "items": items})
@watchlist_bp.route("/watchlist", methods=["POST"])
@require_verified
def add_watchlist():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "A JSON object is required"}), 400

    material_id = data.get("material_id")
    if type(material_id) is not int or material_id <= 0:
        return jsonify({"error": "A valid material_id is required"}), 400

    material = db.query_one(
        "SELECT id FROM materials WHERE id = %s", (material_id,)
    )
    if material is None:
        return jsonify({"error": "Material not found"}), 404

    db.execute(
        """
        INSERT INTO watchlists (user_id, material_id)
        VALUES (%s, %s)
        ON CONFLICT (user_id, material_id) DO NOTHING
        """,
        (current_user_id(), material_id),
    )
    return jsonify({"message": "Item is on your watchlist", "material_id": material_id}), 200


@watchlist_bp.route("/watchlist/<int:material_id>", methods=["DELETE"])
@require_verified
def remove_watchlist(material_id):
    if material_id <= 0:
        return jsonify({"error": "A valid material_id is required"}), 400

    db.execute(
        "DELETE FROM watchlists WHERE user_id = %s AND material_id = %s",
        (current_user_id(), material_id),
    )
    return jsonify({
        "message": "Item is off your watchlist",
        "material_id": material_id,
    }), 200
