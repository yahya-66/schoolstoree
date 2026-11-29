import os
from flask import Flask
from config import config
from app.extensions import db, login_manager, migrate, csrf


def create_app(config_name: str = 'default') -> Flask:
    """Application factory — creates and configures the Flask app."""

    app = Flask(__name__, instance_relative_config=False)

    # ------------------------------------------------------------------ #
    #  Load configuration                                                  #
    # ------------------------------------------------------------------ #
    app.config.from_object(config[config_name])

    # Ensure the upload folder exists
    os.makedirs(app.config.get('UPLOAD_FOLDER', ''), exist_ok=True)
    os.makedirs(app.config['PAYMENT_PROOF_FOLDER'], exist_ok=True)

    # ------------------------------------------------------------------ #
    #  Initialise extensions                                               #
    # ------------------------------------------------------------------ #
    db.init_app(app)
    login_manager.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)

    # ------------------------------------------------------------------ #
    #  User loader for Flask-Login                                         #
    # ------------------------------------------------------------------ #
    from app.models.user import User

    @login_manager.user_loader
    def load_user(user_id: str):
        return User.query.get(int(user_id))

    # ------------------------------------------------------------------ #
    #  Register blueprints                                                 #
    # ------------------------------------------------------------------ #
    from app.routes.auth import auth_bp
    from app.routes.shop import shop_bp
    from app.routes.cart import cart_bp
    from app.routes.orders import orders_bp
    from app.routes.admin import admin_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(shop_bp)
    app.register_blueprint(cart_bp)
    app.register_blueprint(orders_bp)
    app.register_blueprint(admin_bp)

    # ------------------------------------------------------------------ #
    #  Jinja2 globals / filters                                            #
    # ------------------------------------------------------------------ #
    _register_template_helpers(app)

    return app


def _register_template_helpers(app: Flask) -> None:
    """Inject helpers that every template can use."""

    @app.context_processor
    def inject_cart_count():
        """Expose cart item count to every template."""
        from flask import session
        cart = session.get('cart', {})
        count = sum(item['quantity'] for item in cart.values())
        return {'cart_count': count}

    @app.context_processor
    def inject_categories():
        """Expose distinct product categories to every template."""
        from app.models.product import Product
        try:
            categories = (
                db.session.query(Product.category)
                .filter(Product.category.isnot(None), Product.is_active == True)
                .distinct()
                .all()
            )
            return {'categories': [c[0] for c in categories]}
        except Exception:
            return {'categories': []}

    @app.template_filter('currency')
    def currency_filter(value) -> str:
        """Format a number as Indonesian Rupiah: {{ product.price | currency }}."""
        try:
            # Format: Rp 15.000
            amount = int(float(value))
            formatted = f'{amount:,}'.replace(',', '.')
            return f'Rp {formatted}'
        except (TypeError, ValueError):
            return 'Rp 0'

    @app.template_filter('order_status_label')
    def order_status_label(value: str) -> str:
        labels = {
            'refund_pending': 'Menunggu Refund',
            'cancelled': 'Dibatalkan / Canceled',
        }
        return labels.get(value, value.replace('_', ' ').capitalize())

    @app.template_filter('refund_status_label')
    def refund_status_label(order) -> str:
        if order.payment_method != 'qris':
            return ''
        if order.payment_status == 'refunded':
            return 'Sudah Direfund'
        if order.payment_status == 'refund_pending':
            return 'Menunggu Refund'
        if order.refund_request:
            if order.refund_request.status == 'completed':
                return 'Sudah Direfund'
            if order.refund_request.status == 'pending':
                return 'Menunggu Refund'
        if order.status == 'cancelled':
            if order.payment_status == 'rejected':
                return 'Tidak Perlu Refund (Pembayaran Ditolak)'
            return 'Belum Direfund'
        return 'Belum ada pengajuan refund'
