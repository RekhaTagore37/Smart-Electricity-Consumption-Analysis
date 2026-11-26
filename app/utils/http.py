"""JSON API helpers: error responses, decorators, pagination and current-household lookup."""
from __future__ import annotations

from functools import wraps

from flask import abort, jsonify, request, session
from flask_login import current_user

from app.extensions import db
from app.models import Household


def json_error(message: str, status: int = 400, field: str | None = None):
    payload = {"ok": False, "error": message}
    if field:
        payload["field"] = field
    return jsonify(payload), status


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated:
            abort(401)
        if not current_user.is_admin:
            abort(403)
        return view(*args, **kwargs)
    return wrapper


def payload() -> dict:
    data = request.get_json(silent=True)
    if data is None:
        data = request.form.to_dict()
    if not isinstance(data, dict):
        abort(400)
    return data


def paginate(query, default_per_page: int = 10, max_per_page: int = 100):
    page = max(1, request.args.get("page", 1, type=int) or 1)
    per_page = min(max_per_page, max(1, request.args.get("per_page", default_per_page, type=int) or default_per_page))
    if hasattr(query, "paginate"):  # legacy Model.query
        result = query.paginate(page=page, per_page=per_page, error_out=False)
    else:  # 2.0-style select()
        result = db.paginate(query, page=page, per_page=per_page, error_out=False)
    return result, {"page": result.page, "pages": result.pages, "per_page": per_page, "total": result.total}


def current_household(required: bool = True) -> Household | None:
    """The household selected in the session, falling back to the user's first one."""
    hid = session.get("household_id")
    hh = None
    if hid:
        hh = Household.query.filter_by(id=hid, user_id=current_user.id).first()
    if hh is None:
        hh = current_user.households.order_by(Household.id).first()
        if hh:
            session["household_id"] = hh.id
    if hh is None and required:
        abort(409, description="Create a household first.")
    return hh


def owned_or_404(model, obj_id: int):
    """Fetch a household-scoped object that belongs to the current user (IDOR protection)."""
    obj = db.session.get(model, obj_id)
    if obj is None or obj.household.user_id != current_user.id:
        abort(404)
    return obj
