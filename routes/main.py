#Handles the pages that don't belong to a specific resource type

from flask import Blueprint, render_template, request, jsonify
from models import Series, Track, Event, Driver

main_bp = Blueprint('main', __name__)

#Homepage — shows a hero section, a grid of all supported series, and  stats row
@main_bp.route('/')
def index():
    #Fetch all series for index
    series_list = Series.query.order_by(Series.SeriesName).all()

    #Counts for the "At a Glance" stats row
    stats = {
        'series_count':  len(series_list),
        'tracks_count':  Track.query.count(),
        'events_count':  Event.query.count(),
        'drivers_count': Driver.query.count(),
    }

    return render_template('index.html', series_list=series_list, stats=stats)

#Calendar view — renders the monthly calendar UI
@main_bp.route('/calendar')
def calendar():
  
    #fetch all series for calendar
    series_list = Series.query.order_by(Series.SeriesName).all()
    return render_template('calendar.html', series_list=series_list)

#Interactive circuit map
@main_bp.route('/map')
def map_view():
    #Fetch tracks with lat and lng for map
    tracks = Track.query.filter(
        Track.Latitude.isnot(None),
        Track.Longitude.isnot(None)
    ).all()

    tracks_data = [{
        'id':        t.TrackID,
        'name':      t.TrackName,
        'fia_grade': t.FIA_Grade,
        'lat':       t.Latitude,
        'lng':       t.Longitude
    } for t in tracks]

    return render_template('map.html', tracks_data=tracks_data)

#Live search endpoint - returns up to 5 matching results per category as JSON
@main_bp.route('/search')
def search():
     #Get search query
    q = request.args.get('q', '').strip()
    results = {'tracks': [], 'events': [], 'series': []}

    if q:
        #Query each table with a case-insensitive partial match, limit to 5 each
        tracks = Track.query.filter(Track.TrackName.ilike(f'%{q}%')).limit(5).all()
        events = Event.query.filter(Event.EventName.ilike(f'%{q}%')).limit(5).all()
        series = Series.query.filter(Series.SeriesName.ilike(f'%{q}%')).limit(5).all()

        # Return minimal data  for the dropdown (id, name, type)
        # The `type` field tells the JS which URL to navigate to on click
        results['tracks'] = [{'id': t.TrackID, 'name': t.TrackName, 'type': 'track'} for t in tracks]
        results['events'] = [{'id': e.EventID, 'name': e.EventName, 'type': 'event'} for e in events]
        results['series'] = [{'id': s.SeriesID, 'name': s.SeriesName, 'type': 'series'} for s in series]

    return jsonify(results)
