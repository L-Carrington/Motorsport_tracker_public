import os

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')

    SQLALCHEMY_DATABASE_URI = os.environ.get(
        'DATABASE_URL',
        'mysql+pymysql://user:password@hostname:3306/motorsports_db'
    )

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    #Handle Filess.io free-tier timeouts
    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_recycle': 280,
        'pool_pre_ping': True,
    }

    OPENWEATHER_API_KEY = os.environ.get('OPENWEATHER_API_KEY', '')

