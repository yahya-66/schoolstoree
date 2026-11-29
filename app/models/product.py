from datetime import datetime
from app.extensions import db


class Product(db.Model):
    """A single item available for purchase in the store."""

    __tablename__ = 'products'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    price = db.Column(db.Numeric(10, 2), nullable=False)
    stock = db.Column(db.Integer, default=0, nullable=False)
    image_url = db.Column(db.String(500), nullable=True)
    category = db.Column(db.String(80), nullable=True, index=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    order_items = db.relationship('OrderItem', backref='product', lazy='dynamic')
    # ------------------------------------------------------------------ #
    #  Convenience properties                                              #
    # ------------------------------------------------------------------ #

    @property
    def in_stock(self) -> bool:
        """True when at least one unit is available."""
        return self.stock > 0

    @property
    def display_price(self) -> str:
        """Formatted price string, e.g. '$1.50'."""
        return f'${self.price:,.2f}'

    @property
    def image(self) -> str:
        """Return image_url or a placeholder when none is set."""
        return self.image_url or '/static/images/placeholder.svg'

    def __repr__(self) -> str:
        return f'<Product {self.name}>'


class Review(db.Model):
    """Legacy review records retained for existing databases; no longer exposed."""

    __tablename__ = 'reviews'
    __table_args__ = (
        db.UniqueConstraint('user_id', 'product_id', name='uq_review_user_product'),
        db.CheckConstraint('rating >= 1 AND rating <= 5', name='ck_reviews_rating_range'),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=False, index=True)
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    user = db.relationship('User')
