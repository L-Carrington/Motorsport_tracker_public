#Define tables usinf SQLAlchemy's ORM
from extensions import db
from werkzeug.security import generate_password_hash, check_password_hash

#Tracks favourited by users
favourite_track = db.Table(
    'favouriteTrack',
    db.Column('UserID', db.Integer, db.ForeignKey('User.UserID'), primary_key = True),
    db.Column('TrackID', db.Integer, db.ForeignKey('Track.TrackID'), primary_key = True),
)

#Series favourited by users
favourite_series = db.Table(
    'favouriteSeries',
    db.Column('UserID', db.Integer, db.ForeignKey('User.UserID'), primary_key = True),
    db.Column('SeriesID', db.Integer, db.ForeignKey('Series.SeriesID'), primary_key = True),
)

#Categories for a series (GT3, open-wheel etc.)
series_category = db.Table(
    'SeriesCategory',
    db.Column('SeriesID', db.Integer, db.ForeignKey('Series.SeriesID'), primary_key = True),
    db.Column('CategoryID', db.Integer, db.ForeignKey('Category.CategoryID'), primary_key = True),
)

#Driver lineup for event entry - can have multiple drivers for an entry (e.g. endurance racing)
event_entry_driver = db.Table(
    'EventEntryDriver',
    db.Column('DriverID', db.Integer, db.ForeignKey('Driver.DriverID'), primary_key = True),
    db.Column('EventID', db.Integer, db.ForeignKey('EventEntry.EntryID'), primary_key = True),
)

#User table
class User(db.Model):
     
    __tablename__ = 'User'

    UserID   = db.Column(db.Integer, primary_key=True, autoincrement=True)
    Username = db.Column(db.String(100), unique=True, nullable=False)
    Password = db.Column(db.String(255), nullable=False)  
    
    favourite_tracks  = db.relationship('Track',  secondary=favourite_track,  backref='favourited_by')
    
    favourite_series  = db.relationship('Series', secondary=favourite_series, backref='favourited_by')

    #Hashb password
    def set_password(self, raw): 
        self.Password = generate_password_hash(raw)

    #Check password for login
    def check_password(self, raw):
        return check_password_hash(self.Password, raw)
    
#Track table
class Track(db.Model):

    __tablename__ = 'Track'

    TrackID   = db.Column(db.Integer, primary_key=True, autoincrement=True)
    TrackName = db.Column(db.String(200), nullable=False)
    FIA_Grade = db.Column(db.String(10))
    Latitude  = db.Column(db.Float)
    Longitude = db.Column(db.Float)

    events = db.relationship('Event', backref='track', lazy='dynamic')

#Series table - motorsport series (e.g. WEC, IMSA, F1)
class Series(db.Model):

    __tablename__ = 'Series'

    SeriesID    = db.Column(db.Integer, primary_key=True, autoincrement=True)
    SeriesName  = db.Column(db.String(200), nullable=False)
    Description = db.Column(db.Text)

    events     = db.relationship('Event',    backref='series',  lazy='dynamic')
   
    categories = db.relationship('Category', secondary=series_category, backref='series_list')

#Event table - motorsport event (e.g. race/qualifying)
class Event(db.Model):

    __tablename__ = 'Event'

    EventID       = db.Column(db.Integer, primary_key=True, autoincrement=True)
    SeriesID      = db.Column(db.Integer, db.ForeignKey('Series.SeriesID'), nullable=False)
    TrackID       = db.Column(db.Integer, db.ForeignKey('Track.TrackID'),  nullable=False)
    EventDateTime = db.Column(db.DateTime)    #Start datetime
    EventName     = db.Column(db.String(200))

    entries = db.relationship('EventEntry', backref='event', lazy='dynamic')


#Category table
#Categories for cars (GT3, open-wheel, LMDH etc.)
class Category(db.Model):

    __tablename__ = 'Category'

    CategoryID   = db.Column(db.Integer, primary_key=True, autoincrement=True)
    CategoryName = db.Column(db.String(100), nullable=False)

#FIA categorisation table
#Driving ranking (Platinum, Gold, Silver, Bronze)
class FIA_Categorisation(db.Model):

    __tablename__ = 'FIA_Categorisation'

    CategorisationID = db.Column(db.Integer, primary_key=True, autoincrement=True)
    Categorisation   = db.Column(db.String(50), nullable=False) 

    drivers = db.relationship('Driver', backref='fia_category', lazy='dynamic')

#Driver table
class Driver(db.Model):

    __tablename__ = 'Driver'

    DriverID         = db.Column(db.Integer, primary_key=True, autoincrement=True)
    DriverName       = db.Column(db.String(200), nullable=False)
    Nationality      = db.Column(db.String(100)) 
    CategorisationID = db.Column(db.Integer, db.ForeignKey('FIA_Categorisation.CategorisationID'))

#Team table
class Team(db.Model):

    __tablename__ = 'Team'

    TeamID   = db.Column(db.Integer, primary_key=True, autoincrement=True)
    TeamName = db.Column(db.String(200), nullable=False)

    entries = db.relationship('EventEntry', backref='team', lazy='dynamic')

#Class table
#Class for an entry - Pro, Pro-am, etc.
class Class(db.Model):

    __tablename__ = 'Class'

    ClassID   = db.Column(db.Integer, primary_key=True, autoincrement=True)
    ClassName = db.Column(db.String(100), nullable=False) 

#Event entry table - entry for a specific event
class EventEntry(db.Model):

    __tablename__ = 'EventEntry'

    EntryID     = db.Column(db.Integer, primary_key=True, autoincrement=True)
    TeamID      = db.Column(db.Integer, db.ForeignKey('Team.TeamID'))
    EventID     = db.Column(db.Integer, db.ForeignKey('Event.EventID'), nullable=False)
    EntryNumber = db.Column(db.Integer)  
    ClassID     = db.Column(db.Integer, db.ForeignKey('Class.ClassID'))
    CategoryID  = db.Column(db.Integer, db.ForeignKey('Category.CategoryID'))

    
    drivers = db.relationship('Driver', secondary=event_entry_driver, backref='entries')

   
    results = db.relationship('Result', backref='entry', uselist=False)

    
    cls = db.relationship('Class',    foreign_keys=[ClassID])
    cat = db.relationship('Category', foreign_keys=[CategoryID])

#Result table - result for an event entry
class Result(db.Model):

    __tablename__ = 'Result'

    ResultID = db.Column(db.Integer, primary_key=True, autoincrement=True)
    EntryID  = db.Column(db.Integer, db.ForeignKey('EventEntry.EntryID'), nullable=False)
    Position = db.Column(db.Integer) 
    Points   = db.Column(db.Float) #Champship points earned
    DNF      = db.Column(db.Boolean, default=False)  #True if car did not finish the race