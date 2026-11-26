from flask import Blueprint, jsonify, redirect, render_template, url_for
from flask_login import current_user

from app.extensions import db

main_bp = Blueprint("main", __name__)


@main_bp.get("/")
def index():
    return render_template("pages/landing.html")


@main_bp.get("/methodology")
def methodology():
    return render_template("pages/methodology.html")


@main_bp.get("/start")
def start():
    if current_user.is_authenticated:
        return redirect(url_for("pages.dashboard"))
    return redirect(url_for("auth.register"))


@main_bp.get("/health")
def health():
    db.session.execute(db.text("SELECT 1"))
    return jsonify(status="ok")
