from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db, login_manager
from app.models.base import TimestampMixin

ROLE_USER = "user"
ROLE_ADMIN = "admin"


class User(UserMixin, TimestampMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), nullable=False, unique=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default=ROLE_USER)
    active = db.Column(db.Boolean, nullable=False, default=True)

    households = db.relationship(
        "Household", back_populates="owner", cascade="all, delete-orphan", lazy="dynamic"
    )

    __table_args__ = (db.CheckConstraint(f"role IN ('{ROLE_USER}', '{ROLE_ADMIN}')", name="ck_user_role"),)

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    @property
    def is_admin(self) -> bool:
        return self.role == ROLE_ADMIN

    @property
    def is_active(self) -> bool:  # Flask-Login hook: deactivated users cannot sign in
        return self.active

    @property
    def initials(self) -> str:
        parts = [p for p in self.name.split() if p]
        return "".join(p[0] for p in parts[:2]).upper() or "U"

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "role": self.role,
            "active": self.active,
            "created_at": self.created_at.isoformat(),
            "household_count": self.households.count(),
        }


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))
