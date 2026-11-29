from datetime import datetime
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from app.extensions import db


class User(UserMixin, db.Model):
    """Staff account or legacy customer account."""

    __tablename__ = 'users'

    ROLE_ADMIN = 'admin'
    ROLE_MANAGER = 'manager'
    ROLE_CASHIER = 'cashier'
    ROLE_CUSTOMER = 'customer'
    STAFF_ROLES = (ROLE_ADMIN, ROLE_MANAGER, ROLE_CASHIER)

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(
        db.String(20),
        nullable=False,
        default=ROLE_CUSTOMER,
        server_default=ROLE_CUSTOMER,
    )
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    orders = db.relationship('Order', backref='customer', lazy='dynamic')

    @property
    def is_active(self) -> bool:
        """Only staff accounts can authenticate; customer checkout is guest-only."""
        return self.role in self.STAFF_ROLES

    # ------------------------------------------------------------------ #
    #  Password helpers                                                    #
    # ------------------------------------------------------------------ #

    def set_password(self, password: str) -> None:
        """Hash *password* and store the digest."""
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        """Return True when *password* matches the stored hash."""
        return check_password_hash(self.password_hash, password)

    # ------------------------------------------------------------------ #
    #  Dunder helpers                                                      #
    # ------------------------------------------------------------------ #

    def __repr__(self) -> str:
        return f'<User {self.username}>'
