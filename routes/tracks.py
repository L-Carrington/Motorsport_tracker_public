from flask import Blueprint, render_template, current_app, abort
from models import Track, Event
import requests 
import datetime

tracks_bp = Blueprint('tracks', __name__)


@tracks_bp.route('/')
def list_tracks():

    tracks = Track.query.order_by(Track.TrackName).all()
    return render_template('tracks/list.html', tracks=tracks)


#Details page for a track
@tracks_bp.route('/<int:track_id>')
def track_detail(track_id):

    track = Track.query.get_or_404(track_id)
    now = datetime.datetime.utcnow()

    #Upcoming and past events at track
    upcoming = (track.events
                .filter(Event.EventDateTime >= now)
                .order_by(Event.EventDateTime.asc())
                .limit(5).all())

    past = (track.events
            .filter(Event.EventDateTime < now)
            .order_by(Event.EventDateTime.desc())
            .limit(5).all())

    #Weather API call
    weather = None

    #Only call API if the circuit has coordinates
    if track.Latitude and track.Longitude:
        api_key = current_app.config.get('OPENWEATHER_API_KEY')

        if api_key:  #Skip if no key
            try:
                resp = requests.get(
                    'https://api.openweathermap.org/data/2.5/weather',
                    params={
                        'lat':   track.Latitude,
                        'lon':   track.Longitude,
                        'appid': api_key,
                        'units': 'metric'   
                    },
                    timeout=5  
                )
                if resp.ok:  
                    weather = resp.json()  
            except Exception:
                
                weather = None

    return render_template('tracks/detail.html',
                           track=track,
                           upcoming=upcoming,
                           past=past,
                           weather=weather)
