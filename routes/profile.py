
from flask import Blueprint, render_template, session, redirect, url_for, request
from models import User, Event, Track, Series
from extensions import db
import datetime

profile_bp = Blueprint('profile', __name__)

#Redirect to login if nor logged in
def _require_login():
    user_id = session.get('user_id')
    if not user_id:
        return None
    return User.query.get(user_id)


@profile_bp.route('/')
#User's dashboard page
def dashboard():
    user = _require_login()
    if user is None:
        #Store the intended destination to redirect back after login
        return redirect(url_for('auth.login'))

    now = datetime.datetime.utcnow()

    #Upcoming events from saved series
    if user.favourite_series:
        saved_series_ids = [s.SeriesID for s in user.favourite_series]
        upcoming_events  = (
            Event.query
            .filter(
                Event.SeriesID.in_(saved_series_ids),
                Event.EventDateTime >= now,
            )
            .order_by(Event.EventDateTime.asc())
            .limit(10)
            .all()
        )
    else:
        upcoming_events = []

    #Next event at each saved circuit 
    track_next_event = {}
    for track in user.favourite_tracks:
        next_evt = (
            Event.query
            .filter(Event.TrackID == track.TrackID, Event.EventDateTime >= now)
            .order_by(Event.EventDateTime.asc())
            .first()
        )
        track_next_event[track.TrackID] = next_evt

    return render_template(
        'profile/dashboard.html',
        user=user,
        upcoming_events=upcoming_events,
        track_next_event=track_next_event,
        now=now,  #Passed to template for the days until  calculation
    )


@profile_bp.route('/favourites')
#Full favourites page
def favourites():
    user = _require_login()
    if user is None:
        return redirect(url_for('auth.login'))

    now = datetime.datetime.utcnow()

    #All upcoming events from saved series
    if user.favourite_series:
        saved_ids = [s.SeriesID for s in user.favourite_series]
        personal_calendar = (
            Event.query
            .filter(Event.SeriesID.in_(saved_ids), Event.EventDateTime >= now)
            .order_by(Event.EventDateTime.asc())
            .all()
        )
    else:
        personal_calendar = []

    # Event counts per saved series 

    series_event_counts = {}
    for s in user.favourite_series:
        series_event_counts[s.SeriesID] = s.events.count()

    return render_template(
        'profile/favourites.html',
        user=user,
        personal_calendar=personal_calendar,
        series_event_counts=series_event_counts,
    )
