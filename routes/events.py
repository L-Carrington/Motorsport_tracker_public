from flask import Blueprint, render_template, abort, jsonify
from models import Event, EventEntry, Result
from sqlalchemy.orm import joinedload
import datetime

events_bp = Blueprint('events', __name__)


@events_bp.route('/<int:event_id>')
def event_detail(event_id):

    event = Event.query.get_or_404(event_id)

    #Load all relationships
    entries = (EventEntry.query
               .filter_by(EventID=event_id)
               .options(
                   joinedload(EventEntry.drivers), 
                   joinedload(EventEntry.team), 
                   joinedload(EventEntry.results), 
                   joinedload(EventEntry.cls), 
                   joinedload(EventEntry.cat)
               )
               .all())

    def sort_key(entry):
        #Sort entries
        if entry.results and entry.results.Position:
            return (0, entry.results.Position) #sort by position if finished
        return (1, entry.EntryNumber or 9999) #Sort by number if DNF

    entries.sort(key=sort_key)

    return render_template('events/detail.html', event=event, entries=entries)


@events_bp.route('/on/<string:date_str>')
def events_on_date(date_str):

    try:
        day = datetime.datetime.strptime(date_str, '%Y-%m-%d')
    except ValueError:
        abort(400) 

    # Query events for day
    next_day = day + datetime.timedelta(days=1)
    events = (Event.query
              .filter(Event.EventDateTime >= day, Event.EventDateTime < next_day)
              .order_by(Event.EventDateTime)
              .all())

    #Serialise to JSON-safe dicts
    data = [{
        'id':       e.EventID,
        'name':     e.EventName,
        'series':   e.series.SeriesName if e.series else '',
        'track':    e.track.TrackName   if e.track  else '',
        'datetime': e.EventDateTime.isoformat() if e.EventDateTime else None
    } for e in events]

    return jsonify(data)
