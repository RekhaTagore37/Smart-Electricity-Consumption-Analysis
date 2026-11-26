from urllib.parse import urlsplit

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.extensions import db
from app.models import Household, User
from app.services.billing import default_plan
from app.utils import validators as v

auth_bp = Blueprint("auth", __name__)


def _safe_next(target: str | None) -> str:
    if target and not urlsplit(target).netloc and target.startswith("/") and not target.startswith("//"):
        return target
    return url_for("pages.dashboard")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("pages.dashboard"))
    errors, form = {}, {}
    if request.method == "POST":
        form = request.form.to_dict()
        try:
            email = v.email(form)
            password = form.get("password") or ""
            if not password:
                raise v.ValidationError("Password is required.", "password")
            user = User.query.filter_by(email=email).first()
            if not user or not user.check_password(password):
                raise v.ValidationError("Incorrect email or password.", "password")
            if not user.active:
                raise v.ValidationError("This account has been deactivated. Contact an administrator.", "email")
            session.clear()
            login_user(user, remember=bool(form.get("remember")))
            flash(f"Welcome back, {user.name.split()[0]}.", "success")
            return redirect(_safe_next(request.args.get("next")))
        except v.ValidationError as exc:
            errors[exc.field or "form"] = str(exc)
    return render_template("pages/auth/login.html", errors=errors, form=form), (400 if errors else 200)


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("pages.dashboard"))
    errors, form = {}, {}
    if request.method == "POST":
        form = request.form.to_dict()
        try:
            name = v.text(form, "name", "Full name", 2, 120)
            email = v.email(form)
            password = v.password(form)
            if password != form.get("confirm_password"):
                raise v.ValidationError("Passwords do not match.", "confirm_password")
            if User.query.filter_by(email=email).first():
                raise v.ValidationError("An account with this email already exists.", "email")

            user = User(name=name, email=email)
            user.set_password(password)
            db.session.add(user)
            db.session.flush()
            db.session.add(Household(
                user_id=user.id, name="My Home", state="Telangana",
                threshold_units=current_app.config["DEFAULT_THRESHOLD_UNITS"],
                tariff_plan_id=(default_plan().id if default_plan() else None),
            ))
            db.session.commit()
            session.clear()
            login_user(user)
            flash("Account created. Add your monthly readings to get your first forecast.", "success")
            return redirect(url_for("pages.readings"))
        except v.ValidationError as exc:
            errors[exc.field or "form"] = str(exc)
    return render_template("pages/auth/register.html", errors=errors, form=form), (400 if errors else 200)


@auth_bp.post("/logout")
@login_required
def logout():
    logout_user()
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("main.index"))
