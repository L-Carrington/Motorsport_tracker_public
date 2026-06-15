
#API Endpoint Tests
import datetime
import json
import unittest

from tests.base import FlaskAppTestCase
from extensions import db
from models import Series, Track, Event


class EventsMonthApiTests(FlaskAppTestCase):
    #GET /api/events/month/<year>/<month> responds with application/json
    def test_events_month_returns_json(self):
        response = self.client.get('/api/events/month/2026/6')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content_type, 'application/json')

    #Response body should be a JSON array
    def test_events_month_returns_list(self):
        response = self.client.get('/api/events/month/2026/6')
        data = json.loads(response.data)
        self.assertIsInstance(data, list)

    #Seed an event for June 2026 — it should appear in the June response
    def test_events_month_includes_seeded_event(self):
        self.seed_basic_fixtures()  # Event in June 2026 at 14:00
        response = self.client.get('/api/events/month/2026/6')
        data = json.loads(response.data)

        self.assertGreaterEqual(len(data), 1)
        # At least one event should have test name
        names = [e.get('name', '') for e in data]
        self.assertIn('Test Grand Prix 2026', names)

    #An event in June should not appear in July results
    def test_events_month_excludes_other_months(self):
       
        self.seed_basic_fixtures()
        response = self.client.get('/api/events/month/2026/7')
        data = json.loads(response.data)

        names = [e.get('name', '') for e in data]
        self.assertNotIn('Test Grand Prix 2026', names)

#Tests for the .ics calendar export endpoints
class IcsDownloadTests(FlaskAppTestCase):

    #GET /api/calendar/ics/event/<id> returns text/calendar
    def test_event_ics_returns_calendar_mime_type(self):
        fx = self.seed_basic_fixtures()
        response = self.client.get(f'/api/calendar/ics/event/{fx["event_id"]}')

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content_type.startswith('text/calendar'))

    #The .ics file must contain all the fields required by RFC 5545
    def test_event_ics_contains_required_fields(self):
        fx = self.seed_basic_fixtures()
        response = self.client.get(f'/api/calendar/ics/event/{fx["event_id"]}')
        body = response.data.decode()

        required = [
            'BEGIN:VCALENDAR',
            'VERSION:2.0',
            'BEGIN:VEVENT',
            'UID:',
            'DTSTART:',
            'SUMMARY:',
            'END:VEVENT',
            'END:VCALENDAR',
        ]
        for field in required:
            self.assertIn(field, body, f'.ics missing required field: {field}')

    #The SUMMARY line should contain the event name
    def test_event_ics_contains_event_name(self):
        fx = self.seed_basic_fixtures()
        response = self.client.get(f'/api/calendar/ics/event/{fx["event_id"]}')
        body = response.data.decode()

        self.assertIn('Test Grand Prix 2026', body)

    #Check that line endings are CRLF
    def test_event_ics_uses_crlf_line_endings(self):
        fx = self.seed_basic_fixtures()
        response = self.client.get(f'/api/calendar/ics/event/{fx["event_id"]}')
        body = response.data.decode()

        # Must contain \r\n line endings somewhere
        self.assertIn('\r\n', body, '.ics file must use CRLF line endings')

    #Content-Disposition should set attachment; filename so browsers save the file
    def test_event_ics_has_download_filename(self):
        
        fx = self.seed_basic_fixtures()
        response = self.client.get(f'/api/calendar/ics/event/{fx["event_id"]}')

        disposition = response.headers.get('Content-Disposition', '')
        self.assertIn('attachment', disposition.lower())
        self.assertIn('.ics', disposition)

    #An invalid event ID should return 404, not 500
    def test_event_ics_404_for_unknown_event(self):
        response = self.client.get('/api/calendar/ics/event/999999')
        self.assertEqual(response.status_code, 404)

    #The series ics should wrap every event in its own VEVENT block
    def test_series_ics_contains_multiple_vevents(self):
        fx = self.seed_basic_fixtures()

        # Add a second event to the same series
        event2 = Event(
            SeriesID=fx['series_id'],
            TrackID=fx['track_id'],
            EventName='Second Race',
            EventDateTime=datetime.datetime(2026, 7, 20, 13, 0, 0),
        )
        db.session.add(event2)
        db.session.commit()

        response = self.client.get(f'/api/calendar/ics/series/{fx["series_id"]}')
        body = response.data.decode()

        # Two events → two VEVENT blocks
        vevent_count = body.count('BEGIN:VEVENT')
        self.assertEqual(vevent_count, 2,
                         'Series .ics should have one VEVENT per event')

#Tests for the protected /api/trigger-scrape endpoint
class TriggerScrapeTests(FlaskAppTestCase):

    #A POST with no Authorization header must be rejected
    def test_missing_authorization_returns_401(self):
        response = self.client.post('/api/trigger-scrape')
        self.assertEqual(response.status_code, 401)

    #A POST with an invalid token must be rejected
    def test_wrong_token_returns_401(self):
        response = self.client.post('/api/trigger-scrape', headers={
            'Authorization': 'Bearer wrong-token'
        })
        self.assertEqual(response.status_code, 401)

    #'Bearer' with no token, or the wrong prefix, should fail
    def test_malformed_bearer_header_returns_401(self):
        cases = [
            'Bearer',                        # no token
            'bearer test-scraper-token',     # lowercase
            'token test-scraper-token',      # wrong scheme
        ]
        for auth_header in cases:
            response = self.client.post('/api/trigger-scrape',
                                        headers={'Authorization': auth_header})
            self.assertEqual(response.status_code, 401,
                             f'Malformed header accepted: {auth_header!r}')

    #A correct bearer token should return 202 Accepted
    def test_valid_token_returns_202(self):
        response = self.client.post('/api/trigger-scrape', headers={
            'Authorization': 'Bearer test-scraper-token'
        })
        self.assertEqual(response.status_code, 202)

    #The endpoint is POST-only. A GET should return 405, not 401
    def test_get_method_not_allowed(self):
        response = self.client.get('/api/trigger-scrape')
        self.assertEqual(response.status_code, 405)


if __name__ == '__main__':
    unittest.main()
