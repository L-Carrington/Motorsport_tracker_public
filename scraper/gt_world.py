import re
import datetime
from scraper.base import BaseScraper
from scraper.db_helpers import (
    get_or_create_series, get_or_create_track, get_or_create_event,
    get_or_create_driver, get_or_create_team, get_or_create_entry,
    get_or_create_category, get_or_create_class, get_or_create_fia_categorisation,
    upsert_result, link_driver_to_entry, link_category_to_series,
)


# Points tables
# Sprint Cup
SPRINT_POINTS    = [25, 18, 15, 12, 10,  8,  6,  4,  2,  1,  0,  0,  0,  0,  0]
# Endurance Cup
ENDURANCE_POINTS = [50, 40, 32, 26, 21, 17, 14, 11,  8,  6,  4,  3,  2,  1,  0]


#Hardcoded 2026 calendar seed 
GTWCE_2026_CALENDAR = [
    ('Round 1',              'Circuit Paul Ricard',          'circuit-paul-ricard',    'France',      '2026-04-10', True),
    ('Round 2',              'Brands Hatch',                 'brands-hatch',           'UK',          '2026-05-02', False),
    ('Round 3',              'Monza',                        'monza',                  'Italy',       '2026-05-29', True),
    ('CrowdStrike 24h Spa',  'Circuit de Spa-Francorchamps', 'spa-francorchamps',      'Belgium',     '2026-06-27', True),
    ('Round 5',              'Misano',                       'misano',                 'Italy',       '2026-07-18', False),
    ('Round 6',              'Magny-Cours',                  'magny-cours',            'France',      '2026-08-29', False),
    ('Round 7',              'Nürburgring',                  'nurburgring',            'Germany',     '2026-09-19', True),
    ('Round 8',              'Zandvoort',                    'zandvoort',              'Netherlands', '2026-10-03', False),
    ('Round 9',              'Barcelona',                    'barcelona',              'Spain',       '2026-10-17', False),
    ('Round 10',             'Portimao',                     'portimao',               'Portugal',    '2026-11-07', True),
]

#Pre-defined coordinates for all GTWCE 2026 venues
GTWCE_CIRCUIT_COORDS = {
    'Circuit Paul Ricard':          (43.2506, 5.7914),
    'Brands Hatch':                 (51.3592, 0.2627),
    'Monza':                        (45.6156, 9.2811),
    'Circuit de Spa-Francorchamps': (50.4372, 5.9714),
    'Misano':                       (43.9617, 12.6847),
    'Magny-Cours':                  (46.8642, 3.1637),
    'Nürburgring':                  (50.3356, 6.9475),
    'Zandvoort':                    (52.3888, 4.5409),
    'Barcelona':                    (41.5700, 2.2611),
    'Portimao':                     (37.2274, -8.6268),
}

#Scraper for GT World Challenge Europe
class GTWorldChallengeScraper(BaseScraper):

    BASE_URL      = 'https://www.gt-world-challenge-europe.com'
    REQUEST_DELAY = 2.5

    SEASON = '2026'

    DRIVER_CLASSES = ['Pro Cup', 'Pro-Am Cup', 'Silver Cup', 'Bronze Cup', 'Gold Cup']
    FIA_GRADES     = ['Platinum', 'Gold', 'Silver', 'Bronze']

    def scrape(self):
        self.logger.info('=== GT World Challenge Europe Scrape Start ===')
        self.logger.info(f'Target: {self.BASE_URL}')

        #series record + seed static data
        series, created = get_or_create_series(
            self.session,
            name='GT World Challenge Europe',
            description=(
                'The premier GT3 racing championship in Europe, organised by SRO '
                'Motorsports Group. Features Sprint and Endurance cups at iconic '
                'European circuits.'
            ),
        )
        if created:
            self.logger.info('Created GT World Challenge Europe series record')

        self._seed_categories_and_classes(series)
        self.commit()

        #Calendar
        event_index = self._scrape_calendar(series)
        self.commit()

        #Per-race result pages 
        self._scrape_per_race_results(series, event_index)
        self.commit()

        self.logger.info('=== GT World Challenge Europe Scrape Complete ===')

    #Seed 

    def _seed_categories_and_classes(self, series):
        gt3, _ = get_or_create_category(self.session, 'GT3')
        link_category_to_series(self.session, gt3, series)

        for cls_name in self.DRIVER_CLASSES:
            get_or_create_class(self.session, cls_name)

        for grade in self.FIA_GRADES:
            get_or_create_fia_categorisation(self.session, grade)

        self.session.flush()

    #Discover all 2026 events
    def _scrape_calendar(self, series):
        url = f'{self.BASE_URL}/calendar'
        self.logger.info(f'Fetching calendar: {url}')

        soup = self.get_html(url)
        event_index = {}

        if soup:
            event_index = self._parse_live_calendar(soup)

        #Count events that have a real circuit name
        named = sum(1 for info in event_index.values() if info.get('circuit_name', '').strip())
        self.logger.info(f'Live calendar: {len(event_index)} events, {named} with circuit names')

        #If fewer than 5 events have names the live parse failed — use seed
        if named < 5:
            self.logger.warning(
                f'Live calendar returned only {named} named events — '
                f'falling back to hardcoded 2026 seed.'
            )
            event_index = self._build_seed_calendar()

        self.logger.info(f'Using {len(event_index)} calendar events total')

        # Create Track and Event DB records
        from models import Category
        gt3 = self.session.query(Category).filter_by(CategoryName='GT3').first()

        for key, info in event_index.items():
            if info.get('is_test'):
                self.logger.debug(f'Skipping test day: {info["name"]}')
                continue

            circuit_name = info.get('circuit_name') or info.get('name', '')
            if not circuit_name:
                continue

            country  = info.get('country', '')
            date_str = info.get('date_str', '')
            event_name = self._build_event_name(info)
            event_dt   = _parse_gtwce_date(date_str)

            # Use pre-defined coordinates if available, else geocode
            lat, lng = GTWCE_CIRCUIT_COORDS.get(circuit_name, (None, None))
            if lat is None:
                lat, lng = self.geocode_circuit(circuit_name, country=country or 'Europe')

            track, _ = get_or_create_track(
                self.session,
                name=circuit_name,
                lat=lat,
                lng=lng,
            )

            event, created = get_or_create_event(
                self.session,
                series_id=series.SeriesID,
                track_id=track.TrackID,
                name=event_name,
                event_datetime=event_dt,
            )

            if created:
                self.stats['events_created'] += 1
                self.logger.info(f'  + Event: {event_name}')
            else:
                self.stats['events_updated'] += 1

            info['event_obj'] = event

        return event_index

    #Parse the live /calendar page HTML
    def _parse_live_calendar(self, soup):
        
        event_index = {}

        #Parse Past Events section
        past_section = soup.find(string=re.compile('Past Events', re.I))
        if past_section:
            past_container = past_section.find_parent(['section', 'div', 'ul'])
            if past_container:
                for item in past_container.find_all('li'):
                    info = self._parse_calendar_item(item)
                    if info and info.get('meeting_id'):
                        event_index[info['meeting_id']] = info
                        self.logger.info(f'  Calendar (past): {info["name"]}')

        #Parse upcoming Events section via iCal links
        save_date_links = soup.find_all('a', href=re.compile(r'get_event_calendar\?meeting_id='))
        for link in save_date_links:
            card = link.find_parent('li') or link.find_parent(['div', 'article'])
            if not card:
                continue

            info = self._parse_calendar_item(card)
            if info and info.get('meeting_id'):
                if info['meeting_id'] not in event_index:
                    event_index[info['meeting_id']] = info
                    self.logger.info(f'  Calendar (upcoming): {info["name"]}')

        return event_index

    #Build the event_index from the hardcoded GTWCE_2026_CALENDAR seed
    def _build_seed_calendar(self):
        sprints = 0
        event_index = {}
        for i, (round_label, circuit_name, slug, country, date_str, is_endurance) in enumerate(GTWCE_2026_CALENDAR):
            if is_endurance == True:
                event_index[i] = {
                    'meeting_id':   i,
                    'name':         circuit_name,
                    'circuit_name': circuit_name,
                    'slug':         slug,
                    'country':      country,
                    'date_str':     date_str,
                    'round_label':  round_label,
                    'is_endurance': is_endurance,
                    'is_test':      False,
                    'event_url':    None,
                }
            else:
                sprints += 1
                event_index[i] = {
                    'meeting_id':   i,
                    'name':         circuit_name,
                    'circuit_name': circuit_name,
                    'slug':         slug,
                    'country':      country,
                    'date_str':     date_str,
                    'round_label':  round_label + " race 1",
                    'is_endurance': is_endurance,
                    'is_test':      False,
                    'event_url':    None,
                }
                event_index[10 + sprints] = {
                    'meeting_id':   i,
                    'name':         circuit_name,
                    'circuit_name': circuit_name,
                    'slug':         slug,
                    'country':      country,
                    'date_str':     date_str,
                    'round_label':  round_label + " race 2",
                    'is_endurance': is_endurance,
                    'is_test':      False,
                    'event_url':    None,
                }
            self.logger.info(f'  Seed: {circuit_name} ({round_label})')
        self.logger.info(f'  Seed calendar: {len(event_index)} events, {sprints} sprint rounds')
        return event_index

    # Extract event metadata from a calendar card or list item
    def _parse_calendar_item(self, element):
       
        # Meeting ID from iCal link 
        ical_link  = element.find('a', href=re.compile(r'meeting_id=(\d+)'))
        meeting_id = None
        if ical_link:
            match = re.search(r'meeting_id=(\d+)', ical_link['href'])
            if match:
                meeting_id = int(match.group(1))

        # Event Info URL
        event_link = element.find('a', href=re.compile(r'/event/\d+/'))
        event_url  = event_link['href'] if event_link else None

        #Circuit name — <h3> for upcoming cards, <strong> for past events list
        h3     = element.find('h3')
        strong = element.find('strong')
        circuit_name = ''
        if h3:
            circuit_name = h3.get_text(strip=True)
        elif strong:
            circuit_name = strong.get_text(strip=True)

        #Country — <h4> on the upcoming card layout
        h4      = element.find('h4')
        country = h4.get_text(strip=True) if h4 else ''

        #Date string
        date_els = element.find_all(class_=re.compile(r'date|day|month', re.I))
        if date_els:
            date_str = ' '.join(el.get_text(strip=True) for el in date_els)
        else:
            full_text  = element.get_text(separator=' ', strip=True)
            date_match = re.search(r'(\d{1,2}\s+\w+\s+\d{4})', full_text)
            date_str   = date_match.group(1) if date_match else ''

        #Round label and test day flag
        round_text  = element.get_text(separator=' ', strip=True)
        round_match = re.search(r'(Round\s+\d+|Test Day|Prologue)', round_text, re.I)
        round_label = round_match.group(1) if round_match else ''
        is_test     = bool(re.search(r'test|prologue', round_text, re.I))

        if not circuit_name and not meeting_id:
            return None

        return {
            'meeting_id':   meeting_id,
            'name':         circuit_name,
            'circuit_name': circuit_name,
            'country':      country,
            'date_str':     date_str,
            'round_label':  round_label,
            'event_url':    event_url,
            'is_test':      is_test,
        }

    def _build_event_name(self, info):
        name  = info.get('name', 'GTWCE Event')
        label = info.get('round_label', '')
        if label:
            return f'{name} — {label}'
        return name

    #Scrape full entry/result tables from per-race pages
    def _scrape_per_race_results(self, series, event_index):
        
        from models import Category

        gt3 = self.session.query(Category).filter_by(CategoryName='GT3').first()

        for info in event_index.values():
            if info.get('is_test'):
                continue

            slug  = info.get('slug')
            event = info.get('event_obj')
            if not slug or not event:
                continue

            #Try different race URL patterns
            race_urls = [
                (f'{self.BASE_URL}/results/2026/{slug}/main-race', 'Main Race'),
                (f'{self.BASE_URL}/results/2026/{slug}/race-1', 'Race 1'),
                (f'{self.BASE_URL}/results/2026/{slug}/race-2', 'Race 2'),
            ]

            #for url, race_label in race_urls:
            label = info.get('round_label')
            if label and 'race 1' in label.lower():
                url = race_urls[1][0]
                self.logger.info(f'Fetching per-race results: {info["circuit_name"]} — {label}')
                soup = self.get_html(url)
                if not soup:
                    # 404 or network error — race probably hasn't happened
                    self.logger.debug(f'  No results page at {url} (race likely not yet run)')
                    continue

                count = self._parse_per_race_table(soup, event, gt3, is_endurance=info.get('is_endurance'))
                if count > 0:
                    self.logger.info(f'  {label}: parsed {count} entries')
                else:
                    self.logger.debug(f'  {label}: no parseable rows on page')
                continue
            if label and 'race 2' in label.lower():
                url = race_urls[2][0]
                self.logger.info(f'Fetching per-race results: {info["circuit_name"]} — {label}')
                soup = self.get_html(url)
                if not soup:
                    # 404 or network error — race probably hasn't happened
                    self.logger.debug(f'  No results page at {url} (race likely not yet run)')  
                    continue
                count = self._parse_per_race_table(soup, event, gt3, is_endurance=info.get('is_endurance'))
                if count > 0:
                    self.logger.info(f'  {label}: parsed {count} entries')
                else:
                    self.logger.debug(f'  {label}: no parseable rows on page')
                continue
            else:
                url = race_urls[0][0]
                self.logger.info(f'Fetching per-race results: {info["circuit_name"]} — {label}')
                soup = self.get_html(url)
                if not soup:
                    # 404 or network error — race probably hasn't happened
                    self.logger.debug(f'  No results page at {url} (race likely not yet run)')  
                    continue
                count = self._parse_per_race_table(soup, event, gt3, is_endurance=info.get('is_endurance'))
                if count > 0:
                    self.logger.info(f'  {label}: parsed {count} entries')
                else:
                    self.logger.debug(f'  {label}: no parseable rows on page')
                

            self.commit()
    #Parse a per-race results table
    def _parse_per_race_table(self, soup, event, gt3_category, is_endurance):
       
        from models import Class

        #Try several selectors because some pages wrap the table in a card
        table = (
            soup.select_one('table.results-table')
            or soup.select_one('.results-wrapper table')
            or soup.find('table')
        )
        if not table:
            self.logger.debug('  No <table> found on page')
            return 0

        tbody = table.find('tbody')
        rows  = tbody.find_all('tr') if tbody else table.find_all('tr')[1:]
        if not rows:
            return 0

        #Cache Class records once per table
        class_cache = {}
        for c in self.session.query(Class).all():
            class_cache[c.ClassName.lower()] = c

        processed = 0
        for row in rows:
            cells = row.find_all(['td', 'th'])
            if len(cells) < 6:
                # Not a data row — header/separator/empty
                continue

            # Position
            # "NC" (not classified) is treated as a DNF
            pos_raw  = cells[0].get_text(strip=True)
            is_dnf   = pos_raw.upper() in ('NC', 'DNF', 'DNS', 'DSQ', '')
            position = _safe_int(pos_raw) if not is_dnf else None

            # Car number 
            car_number = _safe_int(cells[1].get_text(strip=True))

            #Class
            class_text = cells[2].get_text(strip=True)
            cls_obj    = class_cache.get(class_text.lower()) if class_text else None

            #Drivers
            drivers_text = cells[3].get_text(strip=True)
            if not drivers_text:
                continue
            driver_names = [d.strip() for d in re.split(r'[,/]', drivers_text) if d.strip()]
            if not driver_names:
                continue

            # Team 
            team_text = cells[4].get_text(strip=True)
            if not team_text:
                continue

            team, created = get_or_create_team(self.session, team_text)
            if created:
                self.stats['teams_created'] += 1

            #Create EventEntry
            entry, _ = get_or_create_entry(
                self.session,
                event_id=event.EventID,
                team_id=team.TeamID,
                entry_number=car_number or 0,
                category_id=gt3_category.CategoryID if gt3_category else None,
                class_id=cls_obj.ClassID if cls_obj else None,
            )

            #Link every co-driver to the entry
            for name in driver_names:
                driver, created_d = get_or_create_driver(self.session, name=name)
                if created_d:
                    self.stats['drivers_created'] += 1
                link_driver_to_entry(self.session, driver, entry)

            # Points 
            pts_table = ENDURANCE_POINTS if is_endurance else SPRINT_POINTS
            points    = 0.0
            if position is not None and 1 <= position <= len(pts_table):
                points = float(pts_table[position - 1])

            #  Save the Result 
            _, created = upsert_result(
                self.session,
                entry_id=entry.EntryID,
                position=position if not is_dnf else None,
                points=points,
                dnf=is_dnf,
            )
            if created:
                self.stats['results_created'] += 1

            processed += 1

        return processed



#Parse GTWCE date strings into Python datetime objects
def _parse_gtwce_date(date_str):
    if not date_str:
        return None

    date_str = re.sub(r'\s+', ' ', date_str.strip())

    try:
        return datetime.datetime.strptime(date_str, '%Y-%m-%d')
    except ValueError:
        pass

    #Remove range separator
    date_clean = re.sub(r'(\d+)\s*[-–]\s*\d+', r'\1', date_str).strip()

    formats = [
        '%d %B %Y',
        '%d %b %Y',
        '%d %B, %Y',
        '%B %d, %Y',
        '%b %d, %Y',
    ]

    for fmt in formats:
        try:
            return datetime.datetime.strptime(date_clean.strip(), fmt)
        except ValueError:
            continue

    return None

#Convert a string to int, returning None if conversion fails
def _safe_int(value):
    try:
        return int(str(value).strip().replace('#', ''))
    except (TypeError, ValueError):
        return None

#Convert a string to float, returning None if conversion fails
def _safe_float(value):
    try:
        return float(str(value).strip().replace(',', ''))
    except (TypeError, ValueError):
        return None
