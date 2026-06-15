#Scrapes schedule, driver roster, race results, and standings for the Kwik Fit British Touring Car Championship (BTCC)

import re
import datetime
from scraper.base import BaseScraper
from scraper.db_helpers import (
    get_or_create_series,
    get_or_create_track,
    get_or_create_event,
    get_or_create_driver,
    get_or_create_team,
    get_or_create_category,
    get_or_create_class,
    get_or_create_entry,
    upsert_result,
    link_driver_to_entry,
    link_category_to_series,
)


# Points table for BTCC 2026 season
BTCC_POINTS = [25, 20, 16, 13, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1]

#Known circuit coordinates 
BTCC_CIRCUIT_COORDS = {
    'Donington Park':     (52.8304, -1.3759),
    'Brands Hatch Indy':  (51.3592, 0.2627),
    'Brands Hatch GP':    (51.3592, 0.2627),   
    'Snetterton':         (52.4647, 0.9427),
    'Oulton Park':        (53.1789, -2.6001),
    'Thruxton':           (51.2086, -1.5989),
    'Knockhill':          (56.1056, -3.4550),
    'Donington Park GP':  (52.8304, -1.3759),  
    'Croft':              (54.4260, -1.5690),
    'Silverstone':        (52.0786, -1.0169),
}

# 2026 calendar seed 
# Format: (round_label, circuit_name, circuit_slug, start_date, end_date)

BTCC_2026_CALENDAR = [
    ('Rounds 1–3',   'Donington Park',    'donington-park',     '2026-04-18', '2026-04-19'),
    ('Rounds 4–6',   'Brands Hatch Indy', 'brands-hatch-indy',  '2026-05-09', '2026-05-10'),
    ('Rounds 7–9',   'Snetterton',        'snetterton',         '2026-05-23', '2026-05-24'),
    ('Rounds 10–12', 'Oulton Park',       'oulton-park',        '2026-06-06', '2026-06-07'),
    ('Rounds 13–15', 'Thruxton',          'thruxton',           '2026-07-25', '2026-07-26'),
    ('Rounds 16–18', 'Knockhill',         'knockhill',          '2026-08-08', '2026-08-09'),
    ('Rounds 19–21', 'Donington Park GP', 'donington-park-gp',  '2026-08-22', '2026-08-23'),
    ('Rounds 22–24', 'Croft',             'croft',              '2026-09-05', '2026-09-06'),
    ('Rounds 25–27', 'Silverstone',       'silverstone',        '2026-09-26', '2026-09-27'),
    ('Rounds 28–30', 'Brands Hatch GP',   'brands-hatch-gp',    '2026-10-10', '2026-10-11'),
]
#FIA circuit grades for BTCC venues
BTCC_CIRCUIT_GRADES = {
    'Donington Park':     '2',   
    'Donington Park GP':  '2',   
    'Brands Hatch Indy':  '2',   
    'Brands Hatch GP':    '2',   
    'Snetterton':         '3',   
    'Oulton Park':        '3',   
    'Thruxton':           '3',   
    'Knockhill':          '3',   
    'Croft':              '3',   
    'Silverstone':        '1',   
}
# Race names for the three races at each round-weekend
BTCC_RACE_NAMES = ['Race 1', 'Race 2', 'Race 3']

# Tab IDs on the results page that correspond to each race session
BTCC_RESULT_TAB_IDS = ['Race1', 'Race2', 'Race3']

#Scraper for the BTCC
class BTCCScraper(BaseScraper):

    BASE_URL      = 'https://btcc.net'
    REQUEST_DELAY = 2.0   

    #Main entry point
    def scrape(self):
        
        self.logger.info('=== BTCC Scrape Start ===')

        #Series and classification setup
        series, _ = get_or_create_series(
            self.session,
            name='BTCC',
            description=(
                'The Kwik Fit British Touring Car Championship — the UK\'s premier '
                'touring car racing series. Three races per round at circuits across '
                'Great Britain, broadcast live on ITV4 and ITVX.'
            ),
        )
        self._seed_classes(series)
        self.commit()

        # Calendar 
        self.logger.info('Phase 1: Scraping calendar...')
        venue_map = self._scrape_calendar(series)
        self.commit()

        #Drivers
        self.logger.info('Phase 2: Scraping driver roster...')
        self._scrape_drivers()
        self.commit()

        # Standings - before results to map drivers to their classes for the results
        self.logger.info('Phase 3: Scraping standings...')
        self._scrape_standings(series)
        self.commit()

        #Race results
        self.logger.info('Phase 4: Scraping race results...')
        self._scrape_all_results(series, venue_map)
        self.commit()

        self.logger.info('=== BTCC Scrape Complete ===')

    #Create category and class records for BTCC
    def _seed_classes(self, series):
        
        tc_cat, _ = get_or_create_category(self.session, 'Touring Car')
        link_category_to_series(self.session, tc_cat, series)

        #The two sub-championships within BTCC
        get_or_create_class(self.session, 'Manufacturer')
        get_or_create_class(self.session, 'Independent')

        self.session.flush()

    
#Build Track and Event records from the hardcoded 2026 calendar seed enriched with live data from each circuit's detail page
    def _scrape_calendar(self, series):
        venue_map = {}

        for round_label, circuit_name, slug, start_date, end_date in BTCC_2026_CALENDAR:
            self.logger.info(f'  Calendar: {circuit_name} ({round_label})')

            #Create track record 
            lat, lng = BTCC_CIRCUIT_COORDS.get(circuit_name, (None, None))

            #If not in coords dict, geocode 
            if lat is None:
                lat, lng = self.geocode_circuit(circuit_name, country='United Kingdom')

            #Optionally enrich with live circuit page data
            circuit_info = self._fetch_circuit_info(slug)

            track, _ = get_or_create_track(
                self.session,
                name=circuit_name,
                lat=lat,
                lng=lng,
                 fia_grade=BTCC_CIRCUIT_GRADES.get(circuit_name),
            )

            #Parse event start datetime
            sunday_date = _parse_iso_date(end_date) 

            #Create one Event record per race with aproximate start times
            race_times = [
                datetime.time(11, 30),  # Race 1 
                datetime.time(14, 40),  # Race 2
                datetime.time(17, 30),  # Race 3
            ]

            round_events = []
            for i, (race_name, race_time) in enumerate(
                zip(BTCC_RACE_NAMES, race_times)
            ):
                event_dt = datetime.datetime.combine(sunday_date, race_time) if sunday_date else None
                full_name = f'BTCC {circuit_name} — {race_name}'

                event, created = get_or_create_event(
                    self.session,
                    series_id=series.SeriesID,
                    track_id=track.TrackID,
                    name=full_name,
                    event_datetime=event_dt,
                )

                if created:
                    self.stats['events_created'] += 1
                else:
                    self.stats['events_updated'] += 1

                round_events.append(event)

            venue_map[slug] = round_events

        return venue_map
    #Fetch the circuit detail page and extract supplementary information
    def _fetch_circuit_info(self, slug):
        
        url = f'{self.BASE_URL}/circuit/{slug}/'
        soup = self.get_html(url)

        if not soup:
            return {}

        info = {}
        page_text = soup.get_text(separator=' ')

        length_match = re.search(r'Circuit Length[:\s]+([\d.]+)\s*miles', page_text, re.I)
        if length_match:
            info['length_miles'] = float(length_match.group(1))
            self.logger.debug(f'  Circuit length: {info["length_miles"]} miles')

        corners_match = re.search(r'Corners[:\s]+(\d+)', page_text, re.I)
        if corners_match:
            info['corners'] = int(corners_match.group(1))

        first_race_match = re.search(r'First BTCC Race[:\s]+(\d{4})', page_text, re.I)
        if first_race_match:
            info['first_btcc_race'] = int(first_race_match.group(1))

        return info


    #Scrape the /drivers/ roster page to create Driver records
    def _scrape_drivers(self):
        
        url = f'{self.BASE_URL}/drivers/'
        self.logger.info(f'Fetching driver roster: {url}')

        soup = self.get_html(url)
        if not soup:
            self.logger.warning('Could not fetch driver roster page')
            return

        #Find all driver links 

        driver_links = soup.find_all('a', href=re.compile(r'/driver/[^/]+/$'))

        #Remove duplicates
        seen_hrefs = set()
        unique_links = []
        for link in driver_links:
            href = link.get('href', '')
            if href not in seen_hrefs and '/driver/' in href:
                seen_hrefs.add(href)
                unique_links.append(link)

        self.logger.info(f'Found {len(unique_links)} driver pages to scrape')

        for link in unique_links:
            driver_url = self._absolute_url(link.get('href', ''))
            if driver_url:
                self._scrape_driver_page(driver_url)
    #Scrape an individual driver bio page and create/update their DB record
    def _scrape_driver_page(self, url):
        
        soup = self.get_html(url)
        if not soup:
            return

        page_text = soup.get_text(separator='\n', strip=True)
        lines     = [l.strip() for l in page_text.splitlines() if l.strip()]

        #Driver name
        h1_tags = soup.find_all('h1')
        name_parts = []
        for h1 in h1_tags:
            text = h1.get_text(strip=True)
            #Skip if  number or very long text
            if text and not text.isdigit() and len(text) < 40:
                name_parts.append(text)

        if len(name_parts) >= 2:
            # First and last name are on separate <h1>s
            full_name = f'{name_parts[0]} {name_parts[1]}'
        elif len(name_parts) == 1:
            full_name = name_parts[0]
        else:
            # Fallback: extract from URL slug
            slug = url.rstrip('/').split('/')[-1]
            full_name = slug.replace('-', ' ').title()

        if not full_name:
            return

        # Nationality 
        nationality = None
        nat_match = re.search(r'Nationality[:\s]+([A-Za-z\s]+?)(?:\n|Date of Birth)', page_text, re.I)
        if nat_match:
            nationality = nat_match.group(1).strip()

        #Team name
        team_name = None
        team_match = re.search(r'Team[:\s]+([^\n]+)', page_text, re.I)
        if team_match:
            team_name = team_match.group(1).strip()

        #Car number
        car_number = None
        for tag in soup.find_all(['h1', 'h2', 'h3', 'span', 'p']):
            text = tag.get_text(strip=True)
            if text.isdigit():
                car_number = int(text)
                break

        #Create/update records
        driver, created = get_or_create_driver(
            self.session,
            name=full_name,
            nationality=nationality,
        )
        if created:
            self.stats['drivers_created'] += 1
            self.logger.info(f'  + Driver: {full_name} ({nationality}) #{car_number}')

        if team_name:
            get_or_create_team(self.session, team_name)

        self.session.flush()

    #Scrape race results for all completed rounds
    def _scrape_all_results(self, series, venue_map):
       
        for round_label, circuit_name, slug, start_date, end_date in BTCC_2026_CALENDAR:
            results_url = f'{self.BASE_URL}/results/race-results/2026-{slug}/'
            self.logger.info(f'Fetching results: {circuit_name} → {results_url}')

            soup = self.get_html(results_url)
            if not soup:
                self.logger.debug(f'  No results page yet for {circuit_name}')
                continue

            events = venue_map.get(slug, [])
            if len(events) < 3:
                self.logger.warning(f'  Expected 3 events for {circuit_name}, got {len(events)}')
                continue

            #Parse results for each of the three races
            any_results = False
            for i, (tab_id, event) in enumerate(zip(BTCC_RESULT_TAB_IDS, events)):
                count = self._parse_race_result_tab(soup, tab_id, event)
                if count > 0:
                    any_results = True
                    self.logger.info(f'  {circuit_name} {BTCC_RACE_NAMES[i]}: {count} entries')
                else:
                    self.logger.debug(f'  {circuit_name} {BTCC_RACE_NAMES[i]}: no data')

            if any_results:
                self.commit()

#Parse one race result table from the results page
    def _parse_race_result_tab(self, soup, tab_id, event):
        
        #Find the section div by its ID
        section = soup.find(id=tab_id)
        if not section:
            # Some pages use different ID formats — try alternatives
            section = soup.find('div', {'id': tab_id.lower()})
            if not section:
                return 0

        table = section.find('table') if section else None
        if not table:
            # Section exists but has no table — race not yet run
            return 0

        rows = table.find('tbody').find_all('tr') if table.find('tbody') else table.find_all('tr')[1:]
        if not rows:
            return 0

        #Get category and class objects 
        from models import Category, Class
        tc_cat  = self.session.query(Category).filter_by(CategoryName='Touring Car').first()
        cls_mfr = self.session.query(Class).filter_by(ClassName='Manufacturer').first()
        cls_ind = self.session.query(Class).filter_by(ClassName='Independent').first()
        class_lookup = {'Manufacturer': cls_mfr, 'Independent': cls_ind}

        driver_class_map = getattr(self, '_driver_class_map', {})

        processed = 0
        for row in rows:
            cells = row.find_all(['td', 'th'])
            if len(cells) < 4:
                continue  # Skip malformed rows

            # Parse position 
            pos_text = cells[0].get_text(strip=True).rstrip('/')
            dnf      = pos_text.upper() == 'DNF'
            position = _safe_int(pos_text) if not dnf else None

            # Parse car number
            # Column 1: car number (e.g. "116")
            car_number = _safe_int(cells[1].get_text(strip=True).rstrip('/'))

            #Parse driver name 
            raw_name  = cells[2].get_text(strip=True).rstrip('/')
            full_name = _normalise_name(raw_name)

            if not full_name:
                continue

            # Parse team name 
            team_name = cells[3].get_text(strip=True).rstrip('/') if len(cells) > 3 else ''

            #Calculate points
            points = 0.0
            if not dnf and position is not None:
                idx    = position - 1
                points = float(BTCC_POINTS[idx]) if idx < len(BTCC_POINTS) else 0.0

            # Get or create driver and team
            driver, created = get_or_create_driver(self.session, name=full_name)
            if created:
                self.stats['drivers_created'] += 1

            team, created = get_or_create_team(
                self.session, team_name or 'Unknown Team'
            )
            if created:
                self.stats['teams_created'] += 1

            # Determine the driver's championship class from the standings page mapping
            class_name = driver_class_map.get(full_name.lower().strip())
            class_obj  = class_lookup.get(class_name) if class_name else None

            #Get or create entry 
            entry, _ = get_or_create_entry(
                self.session,
                event_id=event.EventID,
                team_id=team.TeamID,
                entry_number=car_number or 0,
                category_id=tc_cat.CategoryID if tc_cat else None,
                class_id=class_obj.ClassID if class_obj else None,
            )

            # Link the driver to this entry
            link_driver_to_entry(self.session, driver, entry)

            #Save result
            _, created = upsert_result(
                self.session,
                entry_id=entry.EntryID,
                position=position,
                points=points,
                dnf=dnf,
            )
            if created:
                self.stats['results_created'] += 1

            processed += 1

        return processed

    # Scrape the driver championship standings from /standings/drivers/
    def _scrape_standings(self, series):
        url = f'{self.BASE_URL}/standings/drivers/'
        self.logger.info(f'Fetching standings: {url}')

        soup = self.get_html(url)
        if not soup:
            self.logger.warning('Could not fetch standings page')
            return

        #The standings page has one main <table> on the page
        table = soup.find('table')
        if not table:
            self.logger.warning('No standings table found')
            return

        tbody = table.find('tbody')
        rows  = tbody.find_all('tr') if tbody else table.find_all('tr')[1:]
        self.logger.info(f'Found {len(rows)} driver rows in standings')

        # map class letters to names
        CLASS_MAP = {
            'M': 'Manufacturer',
            'I': 'Independent',
        }


        self._driver_class_map = {}

        for row in rows:
            cells = row.find_all('td')
            if len(cells) < 4:
                continue

            #position
            position = _safe_int(cells[0].get_text(strip=True))

            #car number
            car_number = _safe_int(cells[1].get_text(strip=True))

            # driver name
            driver_name = cells[2].get_text(strip=True)

            # class letter 
            class_letter = cells[3].get_text(strip=True).upper()
            class_name   = CLASS_MAP.get(class_letter, '')

            # total points
            total_points = _safe_float(cells[4].get_text(strip=True)) if len(cells) > 4 else None

            if not driver_name:
                continue

            # Ensure the driver exists in database
            driver, created = get_or_create_driver(self.session, name=driver_name)
            if created:
                self.stats['drivers_created'] += 1

            #Cache the driver's class to apply to their EventEntry rows later
            if class_name:
                self._driver_class_map[driver_name.lower().strip()] = class_name

            self.logger.debug(
                f'  P{position}: {driver_name} ({class_letter}) — {total_points} pts'
            )

        #Also scrape team standings to ensure all team records exist
        self._scrape_team_standings()

        self.session.flush()
    #Scrape /standings/teams/ to ensure all team records exist in the DB
    def _scrape_team_standings(self):
        
        url = f'{self.BASE_URL}/standings/teams/'
        soup = self.get_html(url)
        if not soup:
            return

        table = soup.find('table')
        if not table:
            return

        tbody = table.find('tbody')
        rows  = tbody.find_all('tr') if tbody else table.find_all('tr')[1:]

        for row in rows:
            cells = row.find_all('td')
            if len(cells) < 2:
                continue

            team_name = cells[1].get_text(strip=True) if len(cells) > 1 else ''
            if team_name:
                team, created = get_or_create_team(self.session, team_name)
                if created:
                    self.stats['teams_created'] += 1

    #Convert a relative URL path to a full absolute URL
    def _absolute_url(self, href):
        if not href:
            return ''
        if href.startswith('http'):
            return href
        return self.BASE_URL + ('' if href.startswith('/') else '/') + href



#Convert BTCC result name format to standard title case
def _normalise_name(raw):
   
    if not raw:
        return ''

    #Strip trailing "/" from column headers
    raw = raw.strip().rstrip('/')

    #If the name is all uppercase, title-case the whole thing
    if raw == raw.upper():
        return raw.title()

    #title-case each part of the name
    parts = raw.split()
    normalised_parts = []
    for part in parts:
        # Handle hyphenated parts
        if '-' in part:
            normalised_parts.append('-'.join(p.title() for p in part.split('-')))
        else:
            normalised_parts.append(part.title())

    return ' '.join(normalised_parts)

#Parse a YYYY-MM-DD date string into a Python date object
def _parse_iso_date(date_str):
    if not date_str:
        return None
    try:
        return datetime.datetime.strptime(date_str, '%Y-%m-%d').date()
    except ValueError:
        return None

#Convert a string to int, returning None if conversion fails
def _safe_int(value):
    try:
        return int(str(value).strip().rstrip('/'))
    except (TypeError, ValueError):
        return None

#Convert a string to float, returning None if conversion fails
def _safe_float(value):
    try:
        return float(str(value).strip().rstrip('/').replace(',', ''))
    except (TypeError, ValueError):
        return None
