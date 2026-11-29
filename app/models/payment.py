from app.extensions import db


class StoreSettings(db.Model):
    """Singleton settings row for store-wide payment configuration."""

    __tablename__ = 'store_settings'

    id = db.Column(db.Integer, primary_key=True, default=1)
    qris_image_filename = db.Column(db.String(255), nullable=True)
