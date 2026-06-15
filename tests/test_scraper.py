# Unit tests for utility/helper functions
#Integration tests using a mock DB session for DB helper dunctions
#Tests for the APIs and websites used when scraping
import sys
import os
import unittest
import datetime

# Add the project root to sys.path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)


#Tests for scraper/db_helpers.py using an in-memory SQLite database

class TestDBHelpers(unittest.TestCase):

    #Set up a fresh in-memory SQLite database for each test
    def setUp(self):
        # Set DATABASE_URL to SQLite in-memory before creating the app
        os.environ['DATABASE_URL'] = 'sqlite:///:memory:'

        from app import create_app
        from extensions import db as _db

        self.app = create_app()
        self.app.config['TESTING']           = True
        self.app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'

        with self.app.app_context():
            _db.create_all()  # Create all tables in the in-memory DB

        self._db  = _db
        self._ctx = self.app.app_context()
        self._ctx.push()

    #Drop all tables and close the app context after each test
    def tearDown(self):
        self._db.session.remove()
        self._db.drop_all()
        self._ctx.pop()
        # Remove the override so other tests use the real DB
        os.environ.pop('DATABASE_URL', None)

    #Creating a new series should return created=True
    def test_get_or_create_series_new(self):
        from scraper.db_helpers import get_or_create_series
        series, created = get_or_create_series(
            self._db.session, 'Test Series', 'A test series'
        )
        #check that the series was created with correct details
        self.assertTrue(created)
        self.assertEqual(series.SeriesName, 'Test Series')
        self.assertIsNotNone(series.SeriesID)

    #Fetching the same series twice should return created=False on second call
    def test_get_or_create_series_existing(self):
        from scraper.db_helpers import get_or_create_series
        _, _ = get_or_create_series(self._db.session, 'Test Series')
        self._db.session.flush()
        _, created = get_or_create_series(self._db.session, 'Test Series')
        #Confirm that duplicate wasn't created 
        self.assertFalse(created)

    #Creating a track should populate all provided fields
    def test_get_or_create_track(self):
        from scraper.db_helpers import get_or_create_track
        track, created = get_or_create_track(
            self._db.session, 'Test Circuit',
            fia_grade='1', lat=43.7347, lng=7.4205
        )
        #check that the track was created with correct details
        self.assertTrue(created)
        self.assertEqual(track.FIA_Grade,  '1')
        self.assertAlmostEqual(track.Latitude,  43.7347, places=3)
        self.assertAlmostEqual(track.Longitude,  7.4205, places=3)

    #Creating a driver should work and won't create a duplicate
    def test_get_or_create_driver(self):
        
        from scraper.db_helpers import get_or_create_driver
        d, created = get_or_create_driver(
            self._db.session, 'Test Driver', nationality='British'
        )
        #heck driver is created with set values
        self.assertTrue(created)
        self.assertEqual(d.DriverName,  'Test Driver')
        self.assertEqual(d.Nationality, 'British')

        # Second call should return same driver, not create a duplicate
        d2, created2 = get_or_create_driver(self._db.session, 'Test Driver')
        self.assertFalse(created2)
        self.assertEqual(d.DriverID, d2.DriverID)

    #Upserting a result twice should update, not duplicate
    def test_upsert_result(self):
        from scraper.db_helpers import (
            get_or_create_series, get_or_create_track,
            get_or_create_event, get_or_create_team,
            get_or_create_entry, upsert_result
        )
        import datetime
        #Create linked data in other tables
        series, _ = get_or_create_series(self._db.session, 'S')
        track,  _ = get_or_create_track(self._db.session, 'T')
        event,  _ = get_or_create_event(
            self._db.session, series.SeriesID, track.TrackID,
            'E', datetime.datetime(2025, 1, 1)
        )
        team,   _ = get_or_create_team(self._db.session, 'Team A')
        entry,  _ = get_or_create_entry(
            self._db.session, event.EventID, team.TeamID, 63
        )
        self._db.session.flush()

        # Insert result
        r1, created1 = upsert_result(self._db.session, entry.EntryID, 1, 25.0)
        self.assertTrue(created1)
        self.assertEqual(r1.Position, 1)

        # Update result with position change
        r2, created2 = upsert_result(self._db.session, entry.EntryID, 3, 15.0)
        self.assertFalse(created2)  # Should update, not create
        self.assertEqual(r2.Position, 3)
        self.assertEqual(r2.ResultID, r1.ResultID)  # Same record

    #Linking a driver to an entry twice should not create duplicate rows
    def test_link_driver_to_entry_idempotent(self):
        from scraper.db_helpers import (
            get_or_create_series, get_or_create_track, get_or_create_event,
            get_or_create_team, get_or_create_entry,
            get_or_create_driver, link_driver_to_entry
        )
        import datetime
        #create required records in other tables
        series, _ = get_or_create_series(self._db.session, 'S2')
        track,  _ = get_or_create_track(self._db.session, 'T2')
        event,  _ = get_or_create_event(
            self._db.session, series.SeriesID, track.TrackID,
            'E2', datetime.datetime(2025, 2, 1)
        )
        team,   _ = get_or_create_team(self._db.session, 'Team B')
        entry,  _ = get_or_create_entry(
            self._db.session, event.EventID, team.TeamID, 7
        )
        driver, _ = get_or_create_driver(self._db.session, 'John Smith')
        self._db.session.flush()

        link_driver_to_entry(self._db.session, driver, entry)
        link_driver_to_entry(self._db.session, driver, entry)  # Called again

        # Should still only have one driver linked
        self.assertEqual(len(entry.drivers), 1)



#Tests for utility functions in the updated scraper/gt_world.py

class TestGTWCE2026Utilities(unittest.TestCase):

    def setUp(self):
        from scraper.gt_world import (
            _parse_gtwce_date, _safe_int, _safe_float,
            SPRINT_POINTS, ENDURANCE_POINTS
        )
        self.parse_date        = _parse_gtwce_date
        self.safe_int          = _safe_int
        self.safe_float        = _safe_float
        self.sprint_points     = SPRINT_POINTS
        self.endurance_points  = ENDURANCE_POINTS
    #'10 - 12 April 2026' should return 10 April 2026 (start date)
    def test_parse_date_10_12_april(self):
        result = self.parse_date('10 - 12 April 2026')
        self.assertIsNotNone(result)
        self.assertEqual(result.day,   10)
        self.assertEqual(result.month,  4)
        self.assertEqual(result.year,  2026)
    #'02 MAY 2026' should parse correctly
    def test_parse_date_2_may(self):
        result = self.parse_date('02 MAY 2026')
        self.assertIsNotNone(result)
        self.assertEqual(result.day,   2)
        self.assertEqual(result.month, 5)
    #'29 May 2026' (no range) should parse correctly
    def test_parse_date_single_day(self):
        result = self.parse_date('29 May 2026')
        self.assertIsNotNone(result)
        self.assertEqual(result.day, 29)
    #ISO format should parse correctly
    def test_parse_date_iso(self):
        result = self.parse_date('2026-04-10')
        self.assertEqual(result, datetime.datetime(2026, 4, 10))
    #Empty/None input should return None
    def test_parse_date_empty(self):
        self.assertIsNone(self.parse_date(''))
        self.assertIsNone(self.parse_date(None))
    #"Sprint Cup P1 should award 25 points
    def test_sprint_p1_points(self):
       
        self.assertEqual(self.sprint_points[0], 25)
    #Endurance Cup P1 should award 50 points
    def test_endurance_p1_points(self):
        self.assertEqual(self.endurance_points[0], 50)
    # test Endurance P1 (50) gives more points than Sprint P1 (25)
    def test_sprint_more_than_endurance_for_same_pos(self):
        self.assertGreater(self.endurance_points[0], self.sprint_points[0])
    #Car numbers as strings should parse to int
    def test_safe_int_car_number(self):
        self.assertEqual(self.safe_int('63'), 63)
        self.assertEqual(self.safe_int(' 7 '), 7)
    #Points values should parse to float
    def test_safe_float_points(self):
        self.assertAlmostEqual(self.safe_float('33'), 33.0)
        self.assertAlmostEqual(self.safe_float('25.5'), 25.5)

#Check that external APIs/websites are reachable

class TestNetworkConnectivity(unittest.TestCase):
    """
    Quick check that external APIs are reachable.

    Marked as optional — skip if running offline or in CI without network.
    These aren't true unit tests (they hit real external services) but
    they're very useful for diagnosing scraper issues before a full run.
    """
    #The GT World Challenge Europe website should return HTTP 200


    #Nominatim geocoding should return coordinates for a circuit
    def test_nominatim_geocoding_reachable(self):
        try:
            import requests
            resp = requests.get(
                'https://nominatim.openstreetmap.org/search',
                params={'q': 'Circuit de Monaco', 'format': 'json', 'limit': 1},
                headers={'User-Agent': 'MotorsportsTrackerTest/1.0'},
                timeout=10,
            )
            self.assertEqual(resp.status_code, 200)
            data = resp.json()
            self.assertTrue(len(data) > 0, 'Nominatim returned no results for Monaco')
        except Exception as e:
            self.skipTest(f'Network unavailable or Nominatim unreachable: {e}')


# ── Main ───────────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    # Run all tests verbosely so each test name and result is printed
    unittest.main(verbosity=2)
