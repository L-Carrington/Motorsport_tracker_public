# This file defines API endpoints that return JSON data for the frontend JavaScript.
from flask import Blueprint, jsonify, request, session, Response, current_app
from models import Event, Track, User, Series
from extensions import db
import datetime
import os

api_bp = Blueprint('api', __name__)

#Returns all events in the given year/month as JSON
@api_bp.route('/events/month/<int:year>/<int:month>')
def events_by_month(year, month):
    # Build date range for the month
    start = datetime.datetime(year, month, 1)
    if month == 12:
        end = datetime.datetime(year + 1, 1, 1)   # December wraps to January next year
    else:
        end = datetime.datetime(year, month + 1, 1)

    # Read optional series filter from query string 
    series_ids = request.args.getlist('series', type=int)

    q = Event.query.filter(Event.EventDateTime >= start, Event.EventDateTime < end)
    if series_ids:
        # Only include events whose SeriesID is in the requested list
        q = q.filter(Event.SeriesID.in_(series_ids))

    events = q.order_by(Event.EventDateTime).all()

    return jsonify([{
        'id':        e.EventID,
        'name':      e.EventName,
        'series':    e.series.SeriesName if e.series else '',
        'series_id': e.SeriesID,
        'track':     e.track.TrackName if e.track else '',
        'track_id':  e.TrackID,
        #date for calendar cell matching , datetime for tooltip/panel display 
        'date':      e.EventDateTime.strftime('%Y-%m-%d') if e.EventDateTime else None,
        'datetime':  e.EventDateTime.isoformat() if e.EventDateTime else None,
    } for e in events])

#Returns all circuits with coordinates as a GeoJSON FeatureCollection
@api_bp.route('/tracks/geojson')
def tracks_geojson():
    tracks = Track.query.filter(
        Track.Latitude.isnot(None),
        Track.Longitude.isnot(None)
    ).all()

    features = [{
        'type': 'Feature',
        'geometry': {
            'type': 'Point',
            'coordinates': [t.Longitude, t.Latitude]  
        },
        'properties': {
            'id':        t.TrackID,
            'name':      t.TrackName,
            'fia_grade': t.FIA_Grade,
            'url':       f'/tracks/{t.TrackID}'
        }
    } for t in tracks]

    return jsonify({'type': 'FeatureCollection', 'features': features})

#Add or remove a circuit from the logged-in user's favourites
@api_bp.route('/favourites/track/<int:track_id>', methods=['POST', 'DELETE'])
def toggle_favourite_track(track_id):
    # Check authentication via session
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'error': 'Not authenticated'}), 401

    user  = User.query.get(user_id)
    track = Track.query.get_or_404(track_id)

    if request.method == 'POST':
        # Append only if not already in the list 
        if track not in user.favourite_tracks:
            user.favourite_tracks.append(track)
            db.session.commit()
        return jsonify({'status': 'added'})

    else:  #delete from favourites
        if track in user.favourite_tracks:
            user.favourite_tracks.remove(track)
            db.session.commit()
        return jsonify({'status': 'removed'})

#Add or remove a series from the logged-in user's favourites
@api_bp.route('/favourites/series/<int:series_id>', methods=['POST', 'DELETE'])
def toggle_favourite_series(series_id):
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'error': 'Not authenticated'}), 401

    user   = User.query.get(user_id)
    series = Series.query.get_or_404(series_id)

    if request.method == 'POST':
        if series not in user.favourite_series:
            user.favourite_series.append(series)
            db.session.commit()
        return jsonify({'status': 'added'})

    else:
        if series in user.favourite_series:
            user.favourite_series.remove(series)
            db.session.commit()
        return jsonify({'status': 'removed'})

#Generate and download an iCalendar (.ics) file for a single event
@api_bp.route('/calendar/ics/event/<int:event_id>')
def event_ics(event_id):
    e = Event.query.get_or_404(event_id)

    if not e.EventDateTime:
        # Nothing to export — redirect back to the event page
        return Response('No event datetime set', status=400)

    #Start time in iCal UTC format: 20260418T130000Z
    dt_start = e.EventDateTime.strftime('%Y%m%dT%H%M%SZ')

    #Default the end time to 2 hours after start for calendar apps that require DTEND
    from datetime import timedelta
    dt_end = (e.EventDateTime + timedelta(hours=2)).strftime('%Y%m%dT%H%M%SZ')

    summary  = e.EventName or 'Motorsport Event'
    location = e.track.TrackName if e.track else ''
    series   = e.series.SeriesName if e.series else ''

    #Filename-safe version of the event name for the download dialog
    import re as _re
    safe_name = _re.sub(r'[^A-Za-z0-9_-]+', '_', summary).strip('_') or 'event'

    lines = [
        'BEGIN:VCALENDAR',
        'VERSION:2.0',
        'PRODID:-//Motorsports Tracker//Event Export//EN',
        'CALSCALE:GREGORIAN',
        'METHOD:PUBLISH',
        'BEGIN:VEVENT',
        f'UID:event-{e.EventID}@motorsports-tracker',
        f'DTSTAMP:{dt_start}',
        f'DTSTART:{dt_start}',
        f'DTEND:{dt_end}',
        f'SUMMARY:{summary}',
        f'LOCATION:{location}',
        f'DESCRIPTION:{series} event at {location}'.strip(),
        'END:VEVENT',
        'END:VCALENDAR',
    ]

    ical_content = '\r\n'.join(lines)

    return Response(
        ical_content,
        mimetype='text/calendar',
        headers={
            'Content-Disposition': f'attachment; filename={safe_name}.ics'
        }
    )

#Generate and download an iCalendar (.ics) file for a series
@api_bp.route('/calendar/ics/series/<int:series_id>')
def series_ics(series_id):
    s = Series.query.get_or_404(series_id)
    events = s.events.order_by(Event.EventDateTime).all()

    #Build the iCal file line by line
    lines = [
        'BEGIN:VCALENDAR',
        'VERSION:2.0',
        f'X-WR-CALNAME:{s.SeriesName} - Motorsports Tracker',
        'CALSCALE:GREGORIAN',
    ]

    for e in events:
        if not e.EventDateTime:
            continue  # Skip events with no date set yet

        # Format datetime as iCal UTC string: 20250525T130000Z
        dt = e.EventDateTime.strftime('%Y%m%dT%H%M%SZ')

        lines += [
            'BEGIN:VEVENT',
            f'UID:event-{e.EventID}@motorsports-tracker',   # Globally unique ID
            f'DTSTART:{dt}',
            f'SUMMARY:{e.EventName or "Event"}',
            f'LOCATION:{e.track.TrackName if e.track else ""}',
            'END:VEVENT',
        ]

    lines.append('END:VCALENDAR')

    # Join with CRLF as required by RFC 5545 (iCalendar spec)
    ical_content = '\r\n'.join(lines)

    return Response(
        ical_content,
        mimetype='text/calendar',
        headers={
            # Suggests filename for the download dialog
            'Content-Disposition': f'attachment; filename={s.SeriesName}.ics'
        }
    )

#Endpoint for triggering the scraper via an external cron service
@api_bp.route('/trigger-scrape', methods=['POST'])
def trigger_scrape():
    #Verify the bearer token matches the one stored in environment variables
    expected = os.environ.get('SCRAPER_TOKEN', '')
    auth     = request.headers.get('Authorization', '')


    if not expected or auth != f'Bearer {expected}':
        return jsonify({'error': 'Unauthorized'}), 401

    #Run the scraper in a separate thread to avoid blocking the request
    import threading
    from scraper.imsa     import IMSAScraper
    from scraper.gt_world import GTWorldChallengeScraper
    from scraper.btcc     import BTCCScraper
    from extensions import db

    flask_app = current_app._get_current_object()
    def run_all():
        with flask_app.app_context():
            for ScraperClass in [ GTWorldChallengeScraper, BTCCScraper]:
                try:
                    ScraperClass(db.session).run()
                except Exception as e:
                    current_app.logger.error(f'Scraper failed: {e}')

    thread = threading.Thread(target=run_all)
    thread.daemon = True
    thread.start()

    return jsonify({'status': 'scrape started'}), 202
