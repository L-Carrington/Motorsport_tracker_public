import re
import datetime
from scraper.base import BaseScraper
from scraper.db_helpers import (
    get_or_create_series, get_or_create_track, get_or_create_event,
    get_or_create_driver, get_or_create_team, get_or_create_entry,
    get_or_create_category, get_or_create_class, get_or_create_fia_categorisation,
    upsert_result, link_driver_to_entry, link_category_to_series,
)


# Points awarded per finishing position in IMSA 
IMSA_POINTS = [35, 28, 24, 21, 19, 17, 15, 13, 11, 10,  9,  8,  7,  6,  5]

#Pre-defined schedule for 2026 season (used if live scraping fails)
IMSA_2026_SCHEDULE_SEED = [
    ('Rolex 24 at Daytona',                 'Daytona International Speedway', 'Daytona Beach, FL', '2026-01-22', True),
    ('Mobil 1 Twelve Hours of Sebring',     'Sebring International Raceway',  'Sebring, FL',       '2026-03-14', True),
    ('Acura Grand Prix of Long Beach',      'Long Beach Street Circuit',      'Long Beach, CA',    '2026-04-18', False),
    ('TireRack.com Battle on the Midway',   'Mid-Ohio Sports Car Course',     'Lexington, OH',     '2026-05-02', False),
    ('Chevrolet Grand Prix at Belle Isle',  'Detroit Belle Isle Circuit',     'Detroit, MI',       '2026-05-30', False),
    ('Sahlen\'s Six Hours at the Glen',     'Watkins Glen International',     'Watkins Glen, NY',  '2026-06-27', True),
    ('Northeast Grand Prix',                'Lime Rock Park',                 'Lakeville, CT',     '2026-07-18', False),
    ('Road America',                        'Road America',                   'Elkhart Lake, WI',  '2026-08-08', False),
    ('VIR Northeast',                       'Virginia International Raceway', 'Alton, VA',         '2026-08-22', False),
    ('WeatherTech 240',                     'Road Atlanta',                   'Braselton, GA',     '2026-09-26', False),
    ('Petit Le Mans',                       'Road Atlanta',                   'Braselton, GA',     '2026-10-10', True),
]

#Pre-defined circuit coordinates for IMSA tracks
IMSA_CIRCUIT_COORDS = {
    'Daytona International Speedway': (29.1869, -81.0706),
    'Sebring International Raceway':  (27.4544, -81.3483),
    'Long Beach Street Circuit':      (33.7617, -118.1956),
    'Mid-Ohio Sports Car Course':     (40.6944, -82.6439),
    'Detroit Belle Isle Circuit':     (42.3297, -82.9973),
    'Watkins Glen International':     (42.3368, -76.9270),
    'Lime Rock Park':                 (41.9281, -73.3837),
    'Road America':                   (43.7994, -87.9889),
    'Virginia International Raceway': (36.5983, -79.2076),
    'Road Atlanta':                   (34.1497, -83.8144),
}
#Scraper for the IMSA WeatherTech SportsCar Championship
class IMSAScraper(BaseScraper):

    BASE_URL      = 'https://www.imsa.com'
    SCHEDULE_URL  = 'https://www.imsa.com/weathertech/'
    REQUEST_DELAY = 2.0  

    # IMSA categories 
    CATEGORIES = ['GTP', 'LMP2', 'GTD Pro', 'GTD']
    # Driver classes
    CLASSES     = ['Pro', 'Pro-Am', 'Am']

    def scrape(self):
        
        self.logger.info('=== IMSA WeatherTech Scrape Start ===')

        #Ensure the series record exists
        series, created = get_or_create_series(
            self.session,
            name='IMSA WeatherTech SportsCar Championship',
            description=(
                'North America\'s premier sports car racing series featuring '
                'prototype and GT classes at iconic circuits across the US and Canada.'
            ),
        )

        #Pre-create all category and class records
        self._seed_categories_and_classes(series)
        self.commit()

        #Scrape all events
        event_list = self._scrape_schedule(series)
        self.commit()

        #Scrape results for each event found in the schedule
        for event_info in event_list:
            self._scrape_event_results(series, event_info)

        self.commit()
        self.logger.info('=== IMSA WeatherTech Scrape Complete ===')

    #Create all known IMSA categories and classes
    def _seed_categories_and_classes(self, series):
       
        for cat_name in self.CATEGORIES:
            cat, _ = get_or_create_category(self.session, cat_name)
            link_category_to_series(self.session, cat, series)

        for cls_name in self.CLASSES:
            get_or_create_class(self.session, cls_name)

        #FIA driver grades
        for grade in ['Platinum', 'Gold', 'Silver', 'Bronze']:
            get_or_create_fia_categorisation(self.session, grade)

        self.session.flush()
    #Parse the IMSA schedule page to find all race events
    def _scrape_schedule(self, series):
         
        self.logger.info(f'Fetching schedule: {self.SCHEDULE_URL}')

        soup = self.get_html(self.SCHEDULE_URL)
        events = []

        if soup:
            events = self._parse_live_schedule(soup)
        if not events:
            self.logger.warning(
                'Live IMSA schedule returned no events Falling back to hardcoded 2026 seed.'
            )
            events = self._build_seed_schedule(series)

        else:
            self.logger.info(f'Found {len(events)} IMSA events from live site')
            # Still create Track/Event records for live events
            events = self._create_event_records(series, events)
        return events

    #Parse the live imsa.com/weathertech/ page for event data
    def _parse_live_schedule(self, soup):
        events = []

        # Primary selectors 
        event_blocks = soup.select('div.schedule-event, tr.race-row, div.event-item, article.event')

        if not event_blocks:
            # Broad fallback — any container with a date and a link
            self.logger.debug('Primary selectors found nothing, trying broad fallback')
            event_blocks = soup.select('li.event, div.race, tr[data-event]')

        for block in event_blocks:
            name_el = block.select_one('.event-name, h3, h2, .race-name, .event-title')
            name    = name_el.get_text(strip=True) if name_el else ''

            date_el  = block.select_one('.event-date, .date, time, .race-date')
            date_str = date_el.get_text(strip=True) if date_el else ''

            venue_el     = block.select_one('.event-venue, .venue, .track-name, .location')
            circuit_name = venue_el.get_text(strip=True) if venue_el else ''

            results_link = block.select_one('a[href*="results"], a.results-link, a[href*="race-results"]')
            results_url  = ''
            if results_link:
                results_url = self._absolute_url(results_link.get('href', ''))

            if name:
                events.append({
                    'name':         name,
                    'date_str':     date_str,
                    'circuit_name': circuit_name,
                    'results_url':  results_url,
                })
                self.logger.info(f'  Found event: {name}')

        return events

    #Build the event list from the hardcoded seed
    def _build_seed_schedule(self, series):
        events = []

        for event_name, circuit_name, location, date_str, is_endurance in IMSA_2026_SCHEDULE_SEED:
            # Use pre-defined coordinates if available
            lat, lng = IMSA_CIRCUIT_COORDS.get(circuit_name, (None, None))
            if lat is None:
                lat, lng = self.geocode_circuit(circuit_name, country='USA')

            track, _ = get_or_create_track(
                self.session,
                name=circuit_name,
                lat=lat,
                lng=lng,
            )

            event_dt = _parse_imsa_date(date_str)

            event, created = get_or_create_event(
                self.session,
                series_id=series.SeriesID,
                track_id=track.TrackID,
                name=event_name,
                event_datetime=event_dt,
            )

            if created:
                self.stats['events_created'] += 1
                self.logger.info(f'  + Event (seed): {event_name} at {circuit_name}')
            else:
                self.stats['events_updated'] += 1

            events.append({
                'name':         event_name,
                'date_str':     date_str,
                'circuit_name': circuit_name,
                'results_url':  '',   # No results URL from seed
                'event_obj':    event,
            })

        return events

    #Create Track and Event DB records for a list of live-scraped events
    def _create_event_records(self, series, events):
        enriched = []
        for info in events:
            circuit_name = info.get('circuit_name', '')
            date_str     = info.get('date_str', '')
            event_name   = info.get('name', 'IMSA Event')

            lat, lng = IMSA_CIRCUIT_COORDS.get(circuit_name, (None, None))
            if lat is None and circuit_name:
                lat, lng = self.geocode_circuit(circuit_name, country='USA')

            track, _ = get_or_create_track(
                self.session,
                name=circuit_name or event_name,
                lat=lat,
                lng=lng,
            )

            event_dt = _parse_imsa_date(date_str)

            event, created = get_or_create_event(
                self.session,
                series_id=series.SeriesID,
                track_id=track.TrackID,
                name=event_name,
                event_datetime=event_dt,
            )

            if created:
                self.stats['events_created'] += 1
            else:
                self.stats['events_updated'] += 1

            info['event_obj'] = event
            enriched.append(info)

        return enriched
    #Parse the results page for a single IMSA event
    def _scrape_event_results(self, series, event_info):
       
        event_name   = event_info['name']
        event_obj   = event_info.get('event_obj')
        results_url  = event_info.get('results_url', '')

        self.logger.info(f'Scraping results: {event_name}')

        if not results_url:
            self.logger.debug(f'No results URL for {event_name} — skipping')
            return

        if not event_obj:
            self.logger.debug(f'No event object for {event_name} — skipping')
            return

        self.logger.info(f'Scraping results: {event_name}')

        soup = self.get_html(results_url)
        if not soup:
            self.logger.warning(f'Could not fetch results for {event_name}')
            return

        rows = soup.select('table.results-table tbody tr, .result-row')
        if not rows:
            self.logger.warning(f'No result rows found on {results_url}')
            return

        for row in rows:
            self._process_result_row(event_obj, row)

        self.commit()




    def _process_result_row(self, event, row):
        """
        Parse one row from an IMSA results table and save to the database.
        """
        #Extract position
        pos_el   = row.select_one('td.position, td:nth-child(1)')
        position = _safe_int(pos_el.get_text(strip=True)) if pos_el else None

        #Extract car number
        num_el     = row.select_one('td.car-number, td.number')
        car_number = _safe_int(num_el.get_text(strip=True)) if num_el else None

        # Extract category/class
        class_el   = row.select_one('td.class, td.category')
        class_text = class_el.get_text(strip=True) if class_el else ''

        #Map the class text to Category and Class records
        category_name = _parse_imsa_category(class_text)
        class_name    = _parse_imsa_class(class_text)

        from models import Category, Class
        cat_obj = (
            self.session.query(Category).filter_by(CategoryName=category_name).first()
        ) if category_name else None

        cls_obj = (
            self.session.query(Class).filter_by(ClassName=class_name).first()
        ) if class_name else None

        # Extract team name 
        team_el   = row.select_one('td.team, td.constructor')
        team_name = team_el.get_text(strip=True) if team_el else ''
        team, created = get_or_create_team(self.session, team_name or 'Unknown Team')
        if created:
            self.stats['teams_created'] += 1

        # Get or create entry 
        entry, _ = get_or_create_entry(
            self.session,
            event_id=event.EventID,
            team_id=team.TeamID,
            entry_number=car_number or 0,
            category_id=cat_obj.CategoryID if cat_obj else None,
            class_id=cls_obj.ClassID       if cls_obj else None,
        )

        #Extract drivers 
        driver_els = row.select('span.driver-name, td.driver')
        grade_els  = row.select('span.driver-grade, span.fia-grade')

        for i, driver_el in enumerate(driver_els):
            driver_name = driver_el.get_text(strip=True)
            if not driver_name:
                continue
            #Get the FIA grade for driver
            fia_grade_name = None
            if i < len(grade_els):
                fia_grade_name = grade_els[i].get_text(strip=True)

            fia_cat = None
            if fia_grade_name:
                from models import FIA_Categorisation
                fia_cat = (
                    self.session.query(FIA_Categorisation)
                    .filter_by(Categorisation=fia_grade_name)
                    .first()
                )

            driver, created = get_or_create_driver(
                self.session,
                name=driver_name,
                fia_cat_id=fia_cat.CategorisationID if fia_cat else None,
            )
            if created:
                self.stats['drivers_created'] += 1

            link_driver_to_entry(self.session, driver, entry)

        # Extract points
        pts_el = row.select_one('td.points')
        points = _safe_float(pts_el.get_text(strip=True)) if pts_el else None

        #If no points cell, calculate from position using IMSA points table
        if points is None and position is not None:
            points = _imsa_points_for_position(position)

        dnf = (position is None) or (position == 0)

        #Save result
        _, created = upsert_result(
            self.session,
            entry_id=entry.EntryID,
            position=position if not dnf else None,
            points=points or 0,
            dnf=dnf,
        )
        if created:
            self.stats['results_created'] += 1


    #Convert a relative URL to absolute
    def _absolute_url(self, href):

        if not href:
            return ''
        if href.startswith('http'):
            return href
        return self.BASE_URL + href


#Parse an IMSA date string into a Python datetime
def _parse_imsa_date(date_str):
    if not date_str:
        return None

    try:
        return datetime.datetime.strptime(date_str, '%Y-%m-%d')
    except ValueError:
        pass

    # Remove the date range
    date_clean = re.sub(r'(\d+)-\d+', r'\1', date_str)

    for fmt in ['%B %d, %Y', '%b %d, %Y', '%d %B %Y']:
        try:
            return datetime.datetime.strptime(date_clean.strip(), fmt)
        except ValueError:
            continue

    return None

#Extract car category
def _parse_imsa_category(text):
    text_upper = text.upper()
    if 'GTP' in text_upper:
        return 'GTP'
    if 'LMP2' in text_upper:
        return 'LMP2'
    if 'GTD PRO' in text_upper:
        return 'GTD Pro'
    if 'GTD' in text_upper:
        return 'GTD'
    return None

#Extract driver class
def _parse_imsa_class(text):
    text_upper = text.upper()
    if 'PRO-AM' in text_upper or 'PROAM' in text_upper:
        return 'Pro-Am'
    if 'PRO' in text_upper:
        return 'Pro'
    if 'AM' in text_upper:
        return 'Am'
    return None

#look up championship points for a finishing position
def _imsa_points_for_position(position):
    
    if position is None or position <= 0:
        return 0
    idx = position - 1  
    return float(IMSA_POINTS[idx]) if idx < len(IMSA_POINTS) else 0.0

#Convert a string to int
def _safe_int(value):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None

#Convert a string to float
def _safe_float(value):
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None
