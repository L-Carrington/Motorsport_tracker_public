from flask import Blueprint, render_template, abort
from models import Series, Event
import datetime

series_bp = Blueprint('series', __name__)


@series_bp.route('/')
def list_series():
    all_series = Series.query.order_by(Series.SeriesName).all()
    return render_template('series/list.html', series_list=all_series)


#Details page for a series
@series_bp.route('/<int:series_id>')
def series_detail(series_id):
    s = Series.query.get_or_404(series_id)
    now = datetime.datetime.utcnow()

 
    upcoming = (s.events
                .filter(Event.EventDateTime >= now)
                .order_by(Event.EventDateTime.asc()) #Soonest first
                .limit(10).all())

    past = (s.events
            .filter(Event.EventDateTime < now)
            .order_by(Event.EventDateTime.desc()) #most recent first
            .limit(10).all())

    return render_template('series/detail.html', series=s, upcoming=upcoming, past=past)


#All events for a series
@series_bp.route('/<int:series_id>/events')
def series_events(series_id):

    s = Series.query.get_or_404(series_id)
    events = s.events.order_by(Event.EventDateTime.asc()).all()
    return render_template('series/events.html', series=s, events=events)
