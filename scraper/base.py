#Provide shared template for scraper for each series
import time
import logging
import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


#Logging setup - logger for each series
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s  %(name)-20s  %(levelname)-8s  %(message)s',
    datefmt='%H:%M:%S',
)


class BaseScraper:

    #HTTP behaviour
    BASE_URL        = '' 
    REQUEST_DELAY   = 1.5  #Seconds between requests
    REQUEST_TIMEOUT = 15   #Seconds before timing out a request

    #Browser-like User-Agent header so servers don't block the scraper

    HEADERS = {
        'User-Agent': (
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
            'AppleWebKit/537.36 (KHTML, like Gecko) '
            'Chrome/124.0.0.0 Safari/537.36'
        ),
        'Accept':          'text/html,application/xhtml+xml,application/json,*/*',
        'Accept-Language': 'en-GB,en;q=0.9',
    }

    #Initialise scaper
    def __init__(self, db_session):

        self.session = db_session

        #Get logger for scraper
        self.logger = logging.getLogger(self.__class__.__name__)

        #Build an HTTP session with automatic retry logic.
        self.http = self._build_http_session()

        #Track how many records were created and updated
        self.stats = {
            'events_created':  0,
            'events_updated':  0,
            'drivers_created': 0,
            'teams_created':   0,
            'results_created': 0,
            'errors':          0,
        }

    #Create a requests.Session with retry logic and default headers
    def _build_http_session(self):

        session = requests.Session()

        
        retry_strategy = Retry(
            total=3,                              #Max 3 retries per request
            backoff_factor=1,                     #double wait between retries
            status_forcelist=[429, 500, 502, 503, 504],  #Retry on selected codes
 
        )

        #Mount the retry adapter for both HTTP and HTTPS
        adapter = HTTPAdapter(max_retries=retry_strategy)
        session.mount('http://',  adapter)
        session.mount('https://', adapter)

        #Set default headers for all requests from this session
        session.headers.update(self.HEADERS)

        return session

    #HTTP helpers
    #Fetch a web page and return a BeautifulSoup parsed tree
    def get_html(self, url, params=None):

        self.logger.debug(f'GET HTML {url}')
        time.sleep(self.REQUEST_DELAY) 

        try:
            response = self.http.get(url, params=params, timeout=self.REQUEST_TIMEOUT)
            response.raise_for_status()  #Raises HTTP error 
            return BeautifulSoup(response.text, 'html.parser')

        except requests.exceptions.HTTPError as e:
            self.logger.warning(f'HTTP error fetching {url}: {e}')
            self.stats['errors'] += 1
            return None

        except requests.exceptions.ConnectionError as e:
            self.logger.warning(f'Connection error fetching {url}: {e}')
            self.stats['errors'] += 1
            return None

        except requests.exceptions.Timeout:
            self.logger.warning(f'Timeout fetching {url}')
            self.stats['errors'] += 1
            return None

    #Fetch a JSON API endpoint and return the parsed Python object
    def get_json(self, url, params=None):
        self.logger.debug(f'GET JSON {url}')
        time.sleep(self.REQUEST_DELAY)

        try:
            response = self.http.get(url, params=params, timeout=self.REQUEST_TIMEOUT)
            response.raise_for_status()
            return response.json()

        except requests.exceptions.HTTPError as e:
            self.logger.warning(f'HTTP error fetching JSON {url}: {e}')
            self.stats['errors'] += 1
            return None

        except ValueError as e:
            #Raised when response isn't valid JSON
            self.logger.warning(f'JSON parse error for {url}: {e}')
            self.stats['errors'] += 1
            return None

    #Database helpers

    #Commit the current database transaction
    def commit(self):

        try:
            self.session.commit()
        except Exception as e:
            self.logger.error(f'Database commit failed: {e}')
            self.session.rollback()  #Undo failed transaction
            self.stats['errors'] += 1
            raise  #Re-raise so the calling code knows the commit failed

    #Add an ORM object to the session to catch duplicate key errors
    def safe_add(self, obj):

        try:
            self.session.add(obj)
        except Exception as e:
            self.logger.warning(f'Could not add {obj}: {e}')
            self.session.rollback()
            self.stats['errors'] += 1

    #Geocoding
    #Look up GPS coordinates for a circuit using OpenStreetMap Nominatim
    def geocode_circuit(self, circuit_name, country=None):

        query = circuit_name
        if country:
            query = f'{circuit_name}, {country}'

        self.logger.debug(f'Geocoding: {query}')

        try:
            response = self.http.get(
                'https://nominatim.openstreetmap.org/search',
                params={
                    'q':      query,
                    'format': 'json',
                    'limit':  1, #Get best match
                },
                headers={
                    **self.HEADERS,
                    #Nominatim's terms require identifying app in User-Agent
                    'User-Agent': 'MotorsportsTracker/1.0 (https://motorsport-tracker-18lq.onrender.com/)',




                },
                timeout=10,
            )
            data = response.json()

            if data:
                #Get data from best match
                return float(data[0]['lat']), float(data[0]['lon'])

        except Exception as e:
            self.logger.warning(f'Geocoding failed for "{query}": {e}')

        return None, None  #Coords unknown

    #Logging helpers

    #print summary
    def log_summary(self):
        
        self.logger.info('─' * 50)
        self.logger.info('Scrape complete. Summary:')
        for key, val in self.stats.items():
            self.logger.info(f'  {key:<22} {val}')
        self.logger.info('─' * 50)

    # Abstract interface
    #Main entry point - contain series-specific logic
    def scrape(self):
        raise NotImplementedError(
            f'{self.__class__.__name__} must implement scrape()'
        )

    #Public entry point
    def run(self):
        self.logger.info(f'Starting scrape for {self.__class__.__name__}')
        self.logger.info(f'Target: {self.BASE_URL}')

        try:
            self.scrape()
        except Exception as e:
            self.logger.error(f'Scrape failed with unhandled exception: {e}', exc_info=True)
            self.stats['errors'] += 1
        finally:
            #Always print summary
            self.log_summary()
