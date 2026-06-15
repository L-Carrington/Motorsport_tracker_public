#alculates and displays driver and team/constructor championship standings

from flask import Blueprint, render_template, request
from models import Series, Event, EventEntry, Result, Driver, Team, Category, Class
from extensions import db
from sqlalchemy import func
from collections import defaultdict

standings_bp = Blueprint('standings', __name__)


#Aggregate championship points per driver across all completed events in a series
def _compute_driver_standings(series_id, category_id=None, class_id=None):

    #fetch all completed results for series

    query = (
        db.session.query(Result, EventEntry, Event)
        .join(EventEntry, Result.EntryID == EventEntry.EntryID)
        .join(Event,      EventEntry.EventID == Event.EventID)
        .filter(Event.SeriesID == series_id)
        .filter(Result.Points.isnot(None))          # Only scored results
    )

    # Optional filters — allow viewing standings within a specific car category (GT3, LMP2) or driver class (Pro, Am)
    if category_id:
        query = query.filter(EventEntry.CategoryID == category_id)
    if class_id:
        query = query.filter(EventEntry.ClassID == class_id)

    completed_results = query.all()

    #accumulate stats per driver in a dict keyed by driver_id
    driver_stats = defaultdict(lambda: {
        'points':  0.0,
        'wins':    0,
        'podiums': 0,
        'entries': 0,
        'best':    999,    # Will be updated to actual best position
        'driver':  None,   # Will store the Driver ORM object
    })

    for result, entry, event in completed_results:
        #credit the same points to every driver on the entry
        for driver in entry.drivers:
            stats = driver_stats[driver.DriverID]
            stats['driver']   = driver
            stats['points']  += result.Points or 0
            stats['entries'] += 1

            #Only count finishing position stats if the car didn't retire
            if not result.DNF and result.Position:
                if result.Position == 1:
                    stats['wins'] += 1
                if result.Position <= 3:
                    stats['podiums'] += 1
                # Track best finish 
                stats['best'] = min(stats['best'], result.Position)

    #sort and rank
    # Primary sort: total points descending
    # Tiebreaker: wins descending 
    ranked = sorted(
        [v for v in driver_stats.values() if v['driver'] is not None],
        key=lambda x: (-x['points'], -x['wins'])
    )

    #Add position number (1-indexed) — stored as 'position' in each dict
    for i, row in enumerate(ranked):
        row['position'] = i + 1
        # Replace the placeholder with '—' for drivers with no classified finish
        if row['best'] == 999:
            row['best'] = None

    return ranked

#Aggregate championship points per team across all completed events
def _compute_team_standings(series_id, category_id=None, class_id=None):
    

    query = (
        db.session.query(Result, EventEntry, Event)
        .join(EventEntry, Result.EntryID == EventEntry.EntryID)
        .join(Event,      EventEntry.EventID == Event.EventID)
        .filter(Event.SeriesID == series_id)
        .filter(Result.Points.isnot(None))
        .filter(EventEntry.TeamID.isnot(None))   # Skip entries with no team assigned
    )

    if category_id:
        query = query.filter(EventEntry.CategoryID == category_id)
    if class_id:
        query = query.filter(EventEntry.ClassID == class_id)

    completed_results = query.all()

    # Accumulate per team
    team_stats = defaultdict(lambda: {
        'points':  0.0,
        'wins':    0,
        'podiums': 0,
        'entries': 0,
        'best':    999,
        'team':    None,   # Will store the Team ORM object
    })

    for result, entry, event in completed_results:
        if not entry.team:
            continue   # Skip if no team relationship

        stats = team_stats[entry.TeamID]
        stats['team']    = entry.team
        stats['points'] += result.Points or 0
        stats['entries'] += 1

        if not result.DNF and result.Position:
            if result.Position == 1:
                stats['wins'] += 1
            if result.Position <= 3:
                stats['podiums'] += 1
            stats['best'] = min(stats['best'], result.Position)

    #Sort and rank — same tiebreaker rules as driver standings
    ranked = sorted(
        [v for v in team_stats.values() if v['team'] is not None],
        key=lambda x: (-x['points'], -x['wins'])
    )

    for i, row in enumerate(ranked):
        row['position'] = i + 1
        if row['best'] == 999:
            row['best'] = None

    return ranked

#Fetch the categories and classes available for a series
def _get_filter_options(series_id):

    # Categories linked to this series
    series = Series.query.get(series_id)
    categories = series.categories if series else []

    #Classes used in entries for this series
    class_ids = (
        db.session.query(EventEntry.ClassID)
        .join(Event, EventEntry.EventID == Event.EventID)
        .filter(Event.SeriesID == series_id)
        .filter(EventEntry.ClassID.isnot(None))
        .distinct()
        .all()
    )
    class_id_list = [row[0] for row in class_ids]
    classes = Class.query.filter(Class.ClassID.in_(class_id_list)).all() if class_id_list else []

    return categories, classes


#Routes 

#Standings index — lists all series so the user can pick one to view
@standings_bp.route('/')
def standings_home():
    
    all_series = Series.query.order_by(Series.SeriesName).all()
    return render_template('standings/index.html', series_list=all_series)

#Combined standings page — driver AND team standings side by side
@standings_bp.route('/series/<int:series_id>')
def series_standings(series_id):
   
    series = Series.query.get_or_404(series_id)

    # Read optional filters from URL query string
    category_id = request.args.get('category_id', type=int)
    class_id    = request.args.get('class_id',    type=int)

    #Compute standings
    driver_standings = _compute_driver_standings(series_id, category_id, class_id)
    team_standings   = _compute_team_standings(series_id, category_id, class_id)

    import datetime as _dt
    now = _dt.datetime.utcnow()

    #Fetch all past events in series that have results
    past_events = (
        db.session.query(Event)
        .join(EventEntry, EventEntry.EventID == Event.EventID)
        .join(Result,     Result.EntryID == EventEntry.EntryID)
        .filter(Event.SeriesID == series_id)
        .filter(Event.EventDateTime.isnot(None))
        .filter(Event.EventDateTime <= now)
        .filter(Result.Points.isnot(None))
        .order_by(Event.EventDateTime.asc())
        .distinct()
        .all()
    )

    # Collapse race events into championship rounds by grouping on (TrackID, event-date) as there can be multiple races per round
    rounds_completed = len({
        (e.TrackID, e.EventDateTime.date())
        for e in past_events
        if e.EventDateTime and e.TrackID
    })

    # Only compute round data for the top 5 drivers
    top5_drivers = driver_standings[:5]

    # For each of the top 5 drivers, build a list of their points scored in each past event/round for the chart
    round_data = []
    for row in top5_drivers:
        driver = row['driver']
        event_points = []

        for event in past_events:
            entries_at_event = (
                EventEntry.query
                .join(EventEntry.drivers)
                .filter(Driver.DriverID == driver.DriverID)
                .filter(EventEntry.EventID == event.EventID)
                .all()
            )

            pts = 0.0
            for entry in entries_at_event:
                if entry.results and entry.results.Points:
                    pts += entry.results.Points

            event_points.append({
                'event_id':   event.EventID,
                'event_name': event.EventName or f'Round {past_events.index(event) + 1}',
                'points':     float(pts),
            })

        #Flatten the Driver ORM object to a plain dict — Chart.js only needs the name
        round_data.append({
            'driver': {
                'DriverID':   driver.DriverID,
                'DriverName': driver.DriverName,
            },
            'rounds': event_points,
        })

    #Filter options for the dropdowns (only categories/classes used in this series)
    categories, classes = _get_filter_options(series_id)

    #Selected filter objects
    selected_category = Category.query.get(category_id) if category_id else None
    selected_class    = Class.query.get(class_id)       if class_id    else None

    return render_template(
        'standings/series.html',
        series=series,
        driver_standings=driver_standings[:10],   # Top 10 preview on main page
        team_standings=team_standings[:10],
        full_driver_count=len(driver_standings),  # Total entrants 
        full_team_count=len(team_standings),
        past_events=past_events,
        rounds_completed=rounds_completed,
        round_data=round_data,
        categories=categories,
        classes=classes,
        selected_category=selected_category,
        selected_class=selected_class,
        category_id=category_id,
        class_id=class_id,
    )

#Full driver standings table
@standings_bp.route('/series/<int:series_id>/drivers')
def driver_standings_full(series_id):
   
    series = Series.query.get_or_404(series_id)

    category_id = request.args.get('category_id', type=int)
    class_id    = request.args.get('class_id',    type=int)

    driver_standings = _compute_driver_standings(series_id, category_id, class_id)
    categories, classes = _get_filter_options(series_id)

    selected_category = Category.query.get(category_id) if category_id else None
    selected_class    = Class.query.get(class_id)       if class_id    else None

    return render_template(
        'standings/drivers.html',
        series=series,
        driver_standings=driver_standings,
        categories=categories,
        classes=classes,
        selected_category=selected_category,
        selected_class=selected_class,
        category_id=category_id,
        class_id=class_id,
    )

#ull team/constructor standings table
@standings_bp.route('/series/<int:series_id>/teams')
def team_standings_full(series_id):
   
    series = Series.query.get_or_404(series_id)

    category_id = request.args.get('category_id', type=int)
    class_id    = request.args.get('class_id',    type=int)

    team_standings = _compute_team_standings(series_id, category_id, class_id)
    categories, classes = _get_filter_options(series_id)

    selected_category = Category.query.get(category_id) if category_id else None
    selected_class    = Class.query.get(class_id)       if class_id    else None

    return render_template(
        'standings/teams.html',
        series=series,
        team_standings=team_standings,
        categories=categories,
        classes=classes,
        selected_category=selected_category,
        selected_class=selected_class,
        category_id=category_id,
        class_id=class_id,
    )
