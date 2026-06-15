
import logging
from models import (
    Series, Track, Event, Driver, Team,
    Category, Class, FIA_Categorisation, EventEntry, Result
)

logger = logging.getLogger('db_helpers')

#Find or create a Series record by name
def get_or_create_series(session, name, description=None):
   
    #Check if series name already exists
    existing = session.query(Series).filter_by(SeriesName=name).first()

    if existing:
        #If no description for existing series update record
        if description and not existing.Description:
            existing.Description = description
        return existing, False

    #Create series if it doesn't exist
    series = Series(SeriesName=name, Description=description)
    session.add(series)
    session.flush()  #Assign auto-increment SeriesID without a full commit
    logger.debug(f'Created series: {name}')
    return series, True

#Find or create a Track record by name
def get_or_create_track(session, name, fia_grade=None, lat=None, lng=None):
   
    existing = session.query(Track).filter_by(TrackName=name).first()

    if existing:
        #Fill in missing data if possible
        if fia_grade and not existing.FIA_Grade:
            existing.FIA_Grade = fia_grade
        if lat and not existing.Latitude:
            existing.Latitude  = lat
            existing.Longitude = lng
        return existing, False

    track = Track(
        TrackName=name,
        FIA_Grade=fia_grade,
        Latitude=lat,
        Longitude=lng,
    )
    session.add(track)
    session.flush()
    logger.debug(f'Created track: {name} (FIA Grade {fia_grade})')
    return track, True

#Find or create an Event record
def get_or_create_event(session, series_id, track_id, name, event_datetime):
    #Match on series and name
    existing = (
        session.query(Event)
        .filter_by(SeriesID=series_id, EventName=name)
        .first()
    )

    if existing:
        #Update mutable fields
        existing.TrackID       = track_id
        existing.EventDateTime = event_datetime
        return existing, False

    event = Event(
        SeriesID=series_id,
        TrackID=track_id,
        EventName=name,
        EventDateTime=event_datetime,
    )
    session.add(event)
    session.flush()
    logger.debug(f'Created event: {name}')
    return event, True

#Find or create a Driver record by full name
def get_or_create_driver(session, name, nationality=None, fia_cat_id=None):
    
    existing = session.query(Driver).filter_by(DriverName=name).first()

    if existing:
        #Update missing fields
        if nationality and not existing.Nationality:
            existing.Nationality = nationality
        if fia_cat_id and not existing.CategorisationID:
            existing.CategorisationID = fia_cat_id
        return existing, False

    driver = Driver(
        DriverName=name,
        Nationality=nationality,
        CategorisationID=fia_cat_id,
    )
    session.add(driver)
    session.flush()
    logger.debug(f'Created driver: {name}')
    return driver, True

#Find or create a Team record by name
def get_or_create_team(session, name):
    existing = session.query(Team).filter_by(TeamName=name).first()
    if existing:
        return existing, False

    team = Team(TeamName=name)
    session.add(team)
    session.flush()
    logger.debug(f'Created team: {name}')
    return team, True

#Find or create a Category record
def get_or_create_category(session, name):
    existing = session.query(Category).filter_by(CategoryName=name).first()
    if existing:
        return existing, False

    cat = Category(CategoryName=name)
    session.add(cat)
    session.flush()
    logger.debug(f'Created category: {name}')
    return cat, True

#Find or create a Class record
def get_or_create_class(session, name):
    existing = session.query(Class).filter_by(ClassName=name).first()
    if existing:
        return existing, False

    cls = Class(ClassName=name)
    session.add(cls)
    session.flush()
    logger.debug(f'Created class: {name}')
    return cls, True

# Find or create an FIA_Categorisation record
def get_or_create_fia_categorisation(session, name):
    existing = session.query(FIA_Categorisation).filter_by(Categorisation=name).first()
    if existing:
        return existing, False

    fia_cat = FIA_Categorisation(Categorisation=name)
    session.add(fia_cat)
    session.flush()
    logger.debug(f'Created FIA categorisation: {name}')
    return fia_cat, True

#Find or create an EventEntry record
def get_or_create_entry(session, event_id, team_id, entry_number,
                        category_id=None, class_id=None):
    existing = (
        session.query(EventEntry)
        .filter_by(EventID=event_id, EntryNumber=entry_number)
        .first()
    )

    if existing:
        #Update mutable classification fields
        if team_id:
            existing.TeamID     = team_id
        if category_id:
            existing.CategoryID = category_id
        if class_id:
            existing.ClassID    = class_id
        return existing, False

    entry = EventEntry(
        EventID=event_id,
        TeamID=team_id,
        EntryNumber=entry_number,
        CategoryID=category_id,
        ClassID=class_id,
    )
    session.add(entry)
    session.flush()
    logger.debug(f'Created entry #{entry_number} for event {event_id}')
    return entry, True

#Insert or update a Result record for an entry
def upsert_result(session, entry_id, position, points, dnf=False):
    existing = session.query(Result).filter_by(EntryID=entry_id).first()

    if existing:
        #Always overwrite — results can be updated post-race 
        existing.Position = position
        existing.Points   = points
        existing.DNF      = dnf
        return existing, False

    result = Result(
        EntryID=entry_id,
        Position=position,
        Points=points,
        DNF=dnf,
    )
    session.add(result)
    session.flush()
    return result, True

#Add a driver to an EventEntry's driver list
def link_driver_to_entry(session, driver, entry):
    if driver not in entry.drivers:
        entry.drivers.append(driver)
        logger.debug(f'Linked driver {driver.DriverName} to entry #{entry.EntryNumber}')

#Add a Category to a Series's category list
def link_category_to_series(session, category, series):
    if category not in series.categories:
        series.categories.append(category)
        logger.debug(f'Linked category {category.CategoryName} to series {series.SeriesName}')
