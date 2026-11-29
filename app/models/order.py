from datetime import datetime
import uuid
from app.extensions import db


class Order(db.Model):
    """A completed (or pending) customer order / transaction.

    Supports both logged-in users (user_id set) and guests (user_id=None,
    guest_token set). The guest_token is stored in the browser session so the
    guest can view their confirmation and order history without an account.
    """

    __tablename__ = 'orders'

    # Status constants
    STATUS_PENDING = 'pending'
    STATUS_PAID = 'paid'
    STATUS_SHIPPED = 'shipped'
    STATUS_DELIVERED = 'delivered'
    STATUS_CANCELLED = 'cancelled'
    STATUS_REFUND_PENDING = 'refund_pending'

    VALID_STATUSES = [
        STATUS_PENDING,
        STATUS_PAID,
        STATUS_SHIPPED,
        STATUS_DELIVERED,
        STATUS_CANCELLED,
        STATUS_REFUND_PENDING,
    ]
    PAYMENT_COD = 'cod'
    PAYMENT_QRIS = 'qris'
    PAYMENT_UNPAID = 'unpaid'
    PAYMENT_PENDING_VERIFICATION = 'pending_verification'
    PAYMENT_PAID = 'paid'
    PAYMENT_REJECTED = 'rejected'
    PAYMENT_CANCELLED = 'cancelled'
    PAYMENT_REFUND_PENDING = 'refund_pending'
    PAYMENT_REFUNDED = 'refunded'

    FULFILLMENT_PICKUP = 'pickup'
    FULFILLMENT_CLASS_DELIVERY = 'class_delivery'

    id = db.Column(db.Integer, primary_key=True)
    # Nullable so guests can place orders without an account
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)
    # UUID token stored in the session for guest order access
    guest_token = db.Column(db.String(36), nullable=True, index=True)
    # Unique submission key prevents duplicate orders from repeated checkout POSTs.
    checkout_token = db.Column(db.String(36), nullable=True, unique=True, index=True)
    total_amount = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    status = db.Column(db.String(20), nullable=False, default=STATUS_PENDING)
    payment_method = db.Column(
        db.String(20), nullable=False, default=PAYMENT_COD, server_default=PAYMENT_COD
    )
    payment_status = db.Column(
        db.String(30), nullable=False, default=PAYMENT_UNPAID, server_default=PAYMENT_UNPAID
    )
    payment_proof = db.Column(db.String(500), nullable=True)
    whatsapp_receipt_sent_at = db.Column(db.DateTime, nullable=True)
    whatsapp_receipt_claimed_at = db.Column(db.DateTime, nullable=True)
    fulfillment_method = db.Column(
        db.String(30),
        nullable=False,
        default=FULFILLMENT_PICKUP,
        server_default=FULFILLMENT_PICKUP,
    )
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    # Shipping / contact info captured at checkout
    full_name = db.Column(db.String(200), nullable=True)
    address = db.Column(db.String(400), nullable=True)
    phone = db.Column(db.String(30), nullable=True)

    # Relationships
    items = db.relationship('OrderItem', backref='order', lazy='joined', cascade='all, delete-orphan')
    status_history = db.relationship(
        'OrderStatusHistory',
        backref='order',
        lazy='select',
        cascade='all, delete-orphan',
        order_by='OrderStatusHistory.created_at',
    )
    refund_request = db.relationship(
        'RefundRequest',
        backref='order',
        uselist=False,
        cascade='all, delete-orphan',
    )

    # ------------------------------------------------------------------ #
    #  Helpers & convenience properties                                    #
    # ------------------------------------------------------------------ #

    @staticmethod
    def generate_guest_token() -> str:
        """Return a fresh UUID4 string for use as a guest order token."""
        return str(uuid.uuid4())

    @property
    def is_guest_order(self) -> bool:
        return self.user_id is None

    @property
    def display_total(self) -> str:
        return f'${self.total_amount:,.2f}'

    @property
    def item_count(self) -> int:
        return sum(item.quantity for item in self.items)

    def __repr__(self) -> str:
        return f'<Order #{self.id} – {self.status}>'


class OrderItem(db.Model):
    """A single line item within an Order."""

    __tablename__ = 'order_items'

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=False)
    quantity = db.Column(db.Integer, nullable=False, default=1)
    # Snapshot the unit price at the moment of purchase
    price = db.Column(db.Numeric(10, 2), nullable=False)

    # ------------------------------------------------------------------ #
    #  Convenience properties                                              #
    # ------------------------------------------------------------------ #

    @property
    def subtotal(self):
        return self.price * self.quantity

    @property
    def display_subtotal(self) -> str:
        return f'${self.subtotal:,.2f}'

    def __repr__(self) -> str:
        return f'<OrderItem order={self.order_id} product={self.product_id} qty={self.quantity}>'


class OrderStatusHistory(db.Model):
    """Audit trail for fulfillment and payment status changes."""

    __tablename__ = 'order_status_history'

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=False, index=True)
    event_type = db.Column(db.String(20), nullable=False)
    status = db.Column(db.String(30), nullable=False)
    note = db.Column(db.String(300), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    changed_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)

    changed_by = db.relationship('User')


class RefundRequest(db.Model):
    """Buyer-provided destination and reason for a verified QRIS refund."""

    __tablename__ = 'refund_requests'

    STATUS_PENDING = 'pending'
    STATUS_COMPLETED = 'completed'

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(
        db.Integer, db.ForeignKey('orders.id'), nullable=False, unique=True
    )
    account_holder = db.Column(db.String(200), nullable=False)
    provider = db.Column(db.String(40), nullable=False)
    account_number = db.Column(db.String(80), nullable=False)
    reason = db.Column(db.String(500), nullable=False)
    status = db.Column(db.String(20), nullable=False, default=STATUS_PENDING)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    completed_at = db.Column(db.DateTime, nullable=True)
    completed_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)

    completed_by = db.relationship('User')
