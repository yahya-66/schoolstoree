import os
from dotenv import load_dotenv
from sqlalchemy.engine import URL

load_dotenv()


def _database_uri():
    return os.environ.get('DATABASE_URL') or URL.create(
        'mysql+pymysql',
        username=os.environ.get('DB_USER') or os.environ.get('MYSQL_USER', 'schoolstore'),
        password=os.environ.get('DB_PASSWORD') or os.environ.get('MYSQL_PASSWORD'),
        host=os.environ.get('DB_HOST') or os.environ.get('MYSQL_HOST', 'localhost'),
        port=int(os.environ.get('DB_PORT') or os.environ.get('MYSQL_PORT', '3306')),
        database=os.environ.get('DB_NAME') or os.environ.get('MYSQL_DATABASE', 'schoolstore'),
    )


class Config:
    """Base configuration shared across all environments."""
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'dev-fallback-secret-key'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # Maximum upload size: 4 MB
    MAX_CONTENT_LENGTH = 4 * 1024 * 1024
    UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'app', 'static', 'images', 'uploads')
    PAYMENT_PROOF_FOLDER = os.path.join(
        os.path.dirname(__file__), 'instance', 'payment-proofs'
    )
    FONNTE_TOKEN = os.environ.get('FONNTE_TOKEN', '')
    FONNTE_API_URL = os.environ.get(
        'FONNTE_API_URL',
        'https://api.fonnte.com/send',
    )

    # Default pagination
    PRODUCTS_PER_PAGE = 12


class DevelopmentConfig(Config):
    DEBUG = True
    SQLALCHEMY_DATABASE_URI = _database_uri()


class ProductionConfig(Config):
    DEBUG = False
    SQLALCHEMY_DATABASE_URI = _database_uri()


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    WTF_CSRF_ENABLED = False


config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    'default': DevelopmentConfig,
}
