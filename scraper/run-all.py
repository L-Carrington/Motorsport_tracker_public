
import sys
import os
import argparse
import logging
import datetime

#Add the project root to sys.path so we can import from the app
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from app import create_app
from extensions import db
from scraper.imsa import IMSAScraper
from scraper.gt_world import GTWorldChallengeScraper
from scraper.btcc   import BTCCScraper

#Set up a file loggert
LOG_DIR = os.path.join(PROJECT_ROOT, 'logs')
os.makedirs(LOG_DIR, exist_ok=True)

log_filename = os.path.join(
    LOG_DIR,
    f'scraper_{datetime.datetime.now().strftime("%Y-%m-%d_%H-%M")}.log'
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s  %(name)-22s  %(levelname)-8s  %(message)s',
    datefmt='%H:%M:%S',
    handlers=[
        logging.StreamHandler(),                    #Print to console
        logging.FileHandler(log_filename, 'w'),     #write to file
    ]
)

logger = logging.getLogger('run_all')


# Scraper registry - maps series names to scraper classes.
SCRAPERS = {
    #'imsa':  IMSAScraper,
    'gtwce':   GTWorldChallengeScraper,
    'btcc':    BTCCScraper,
}

#Instantiate and run a single scraper
def run_scraper(scraper_class, session, dry_run=False):
    
    scraper = scraper_class(session)

    #run without commit to database
    if dry_run:
        original_commit = scraper.commit
        def dry_commit():
            logger.info('[DRY RUN] Would commit here — rolling back instead')
            session.rollback()
        scraper.commit = dry_commit

    try:
        scraper.run()
        return True
    except Exception as e:
        logger.error(f'{scraper_class.__name__} failed: {e}', exc_info=True)
        #Roll back any uncommitted changes
        try:
            session.rollback()
        except Exception:
            pass
        return False

#Parse command-line arguments and run the requested scrapers
def main():
   
    parser = argparse.ArgumentParser(
        description='Motorsports Events Tracker — Data Scraper',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scraper/run_all.py                  # Run all scrapers
  python scraper/run_all.py --series btcc   # Run only BTCC scraper
  python scraper/run_all.py --dry-run        # Test without writing to DB
        """
    )

    parser.add_argument(
        '--series',
        choices=list(SCRAPERS.keys()),
        default=None,
        help='Run only this series scraper (default: run all)'
    )

    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Scrape data but roll back all DB changes (for testing)'
    )

    args = parser.parse_args()

    #Determine which scrapers to run 
    if args.series:
        #Single scraper requested
        scrapers_to_run = {args.series: SCRAPERS[args.series]}
    else:
        #Run all scrapers
        scrapers_to_run = SCRAPERS

    if args.dry_run:
        logger.info('DRY RUN MODE — no changes will be written to the database')

    logger.info(f'Running {len(scrapers_to_run)} scraper(s): {", ".join(scrapers_to_run.keys())}')
    logger.info(f'Log file: {log_filename}')
    logger.info('=' * 60)

    #Run scrapers inside Flask app context - makes db.session, models, and config available.
    app = create_app()

    results = {}   
    start_time = datetime.datetime.now()

    with app.app_context():
        for name, scraper_class in scrapers_to_run.items():
            logger.info(f'\n{"─" * 60}')
            logger.info(f'Starting scraper: {name.upper()}')
            logger.info(f'{"─" * 60}')

            scraper_start = datetime.datetime.now()
            success = run_scraper(scraper_class, db.session, dry_run=args.dry_run)
            elapsed = (datetime.datetime.now() - scraper_start).seconds

            results[name] = success
            status = 'OK' if success else 'FAILED'
            logger.info(f'{name.upper()} scraper: {status} ({elapsed}s)')

    #Final summary 
    total_elapsed = (datetime.datetime.now() - start_time).seconds
    logger.info(f'\n{"=" * 60}')
    logger.info('SCRAPE SUMMARY')
    logger.info(f'{"=" * 60}')
    logger.info(f'Total time: {total_elapsed}s')
    logger.info(f'Log saved to: {log_filename}')

    for name, success in results.items():
        icon = '✓' if success else '✗'
        logger.info(f'  {icon}  {name:<10} {"OK" if success else "FAILED"}')

    #Exit with code 1 if any scraper failed
    failed = [name for name, ok in results.items() if not ok]
    if failed:
        logger.error(f'Failed scrapers: {", ".join(failed)}')
        sys.exit(1)
    else:
        logger.info('All scrapers completed successfully.')
        sys.exit(0)


if __name__ == '__main__':
    main()
