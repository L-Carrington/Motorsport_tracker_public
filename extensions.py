#Create db whilst avoiding circular import between app.py and models.py
from flask_sqlalchemy import SQLAlchemy
#Create the SQLAlchemy instance without attaching it to an app
db = SQLAlchemy()