
#test the routes in routes/main.py
import json
import unittest
from tests.base import FlaskAppTestCase


class HomepageTests(FlaskAppTestCase):
    #GET / returns 200 even with empty database
    def test_homepage_loads_successfully(self):
        
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Motorsport', response.data)



class CalendarTests(FlaskAppTestCase):
    #GET /calendar returns 200
    def test_calendar_page_loads(self):
        response = self.client.get('/calendar')
        self.assertEqual(response.status_code, 200)


class MapTests(FlaskAppTestCase):
    #GET /map returns 200
    def test_map_page_loads(self):
        response = self.client.get('/map')
        self.assertEqual(response.status_code, 200)

    #Tracks with NULL latitude/longitude shouldn't be passed to the map JS
    def test_map_excludes_tracks_without_coordinates(self):

        from extensions import db
        from models import Track

        # One track with coords, one without
        good = Track(TrackName='Has Coords', Latitude=52.0, Longitude=-1.0)
        bad  = Track(TrackName='No Coords')   # Latitude/Longitude default to None
        db.session.add_all([good, bad])
        db.session.commit()

        response = self.client.get('/map')
        body = response.data.decode()

        # 'Has Coords' should appear in the tracks_data JSON embedded in the page
        self.assertIn('Has Coords', body)
        # 'No Coords' should NOT — it was filtered out by the route
        self.assertNotIn('No Coords', body)


class SearchTests(FlaskAppTestCase):
    #GET /search with no ?q parameter returns all-empty result lists
    def test_search_empty_query_returns_empty_lists(self):
        response = self.client.get('/search')
        self.assertEqual(response.status_code, 200)

        data = json.loads(response.data)
        self.assertEqual(data['series'], [])
        self.assertEqual(data['tracks'], [])
        self.assertEqual(data['events'], [])

    #?q=test should find any series whose name contains 'test'
    def test_search_finds_series_by_partial_name(self):
        self.seed_basic_fixtures()  # series name is "Test Series"

        response = self.client.get('/search?q=test')
        data = json.loads(response.data)

        self.assertEqual(len(data['series']), 1)
        self.assertEqual(data['series'][0]['name'], 'Test Series')
        self.assertEqual(data['series'][0]['type'], 'series')
    #Should return matching Tracks alongside series and events
    def test_search_finds_tracks(self):
        self.seed_basic_fixtures()
        response = self.client.get('/search?q=circuit')
        data = json.loads(response.data)

        self.assertEqual(len(data['tracks']), 1)
        self.assertEqual(data['tracks'][0]['name'], 'Test Circuit')
    #the endpoint should return at most 5 per type
    def test_search_limits_to_five_per_category(self):
        from extensions import db
        from models import Series

        for i in range(10):
            db.session.add(Series(SeriesName=f'TestSeries {i}'))
        db.session.commit()

        response = self.client.get('/search?q=TestSeries')
        data = json.loads(response.data)
        self.assertEqual(len(data['series']), 5, 'Search should cap at 5 results per type')

    #?q=TEST should match 'Test Series' with a lowercase T
    def test_search_is_case_insensitive(self):
        self.seed_basic_fixtures()

        response = self.client.get('/search?q=TEST')
        data = json.loads(response.data)
        self.assertEqual(len(data['series']), 1)


if __name__ == '__main__':
    unittest.main()
