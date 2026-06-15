
#Create a base class for test classes to inherit from
import os
import sys
import unittest

# Make the project root importable
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

 #Configure the test database BEFORE importing the app, because app.py reads DATABASE_URL during create_app() 
#create database in memory and asign environment variables
os.environ['DATABASE_URL']   = 'sqlite:///:memory:'
os.environ['SECRET_KEY']     = 'test-secret-key'
os.environ['SCRAPER_TOKEN']  = 'test-scraper-token'

from app import create_app  
from extensions import db   

#Base class for every test that needs a Flask app and database
class FlaskAppTestCase(unittest.TestCase):

    #create the Flask app and database once per test class
    @classmethod
    def setUpClass(cls):
        
        cls.app = create_app()
        # TESTING=True for better error output
        cls.app.config['TESTING'] = True
        # Disable CSRF protection in tests so tokens don't need to be included in every POST
        cls.app.config['WTF_CSRF_ENABLED'] = False

        cls.app_context = cls.app.app_context()
        cls.app_context.push()

        # Create every table defined in models.py
        db.create_all()
    #Drop all tables and pop the app context so the next class starts clean
    @classmethod
    def tearDownClass(cls):
        db.session.remove()
        db.drop_all()
        cls.app_context.pop()
    #Start a fresh test client and roll back any leftover transaction
    def setUp(self):
        self.client = self.app.test_client()
        self.client.testing = True
    #Roll back any uncommitted changes so the next test starts clean
    def tearDown(self):
        db.session.rollback()
        # Clear any rows added during the test so tests don't pollute each other.
        # This is faster than drop_all()/create_all() between tests.
        for table in reversed(db.metadata.sorted_tables):
            db.session.execute(table.delete())
        db.session.commit()

    #Insert a record into eacj model for tests to query
    def seed_basic_fixtures(self):
        from models import Series, Track, Event, User
        import datetime

        series = Series(SeriesName='Test Series', Description='Test description')
        track  = Track(TrackName='Test Circuit', FIA_Grade='1',
                       Latitude=52.0786, Longitude=-1.0169)
        db.session.add_all([series, track])
        db.session.flush()

        event = Event(
            SeriesID=series.SeriesID,
            TrackID=track.TrackID,
            EventName='Test Grand Prix 2026',
            EventDateTime=datetime.datetime(2026, 6, 15, 14, 0, 0),
        )
        user = User(Username='testuser')
        user.set_password('correct-password')

        db.session.add_all([event, user])
        db.session.commit()

        return {
            'series_id': series.SeriesID,
            'track_id':  track.TrackID,
            'event_id':  event.EventID,
            'user_id':   user.UserID,
        }

    #Log a user in by posting to /auth/login. Returns the response
    def login(self, username='testuser', password='correct-password'):
        return self.client.post('/auth/login', data={
            'username': username,
            'password': password,
        }, follow_redirects=True)

    #Logout and clear the session
    def logout(self):
        return self.client.get('/auth/logout', follow_redirects=True)
