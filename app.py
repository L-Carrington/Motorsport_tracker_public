import logging
import click
from flask import Flask, render_template
from config import Config
from extensions import db          
from routes.main      import main_bp      
from routes.series    import series_bp    
from routes.events    import events_bp    
from routes.tracks    import tracks_bp    
from routes.auth      import auth_bp    
from routes.api       import api_bp       
from routes.standings import standings_bp    
from routes.profile   import profile_bp


# Factory function to create the Flask app instance
def create_app():
    app = Flask(__name__)

    #Load config values
    app.config.from_object(Config)

    #Configure logging 
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S',
    )

    #Bind the SQLAlchemy db instance to app
    db.init_app(app)

    # Register each blueprint
    app.register_blueprint(main_bp)                           # / (root)
    app.register_blueprint(series_bp,   url_prefix='/series')    # /series/...
    app.register_blueprint(events_bp,   url_prefix='/events')    # /events/...
    app.register_blueprint(tracks_bp,   url_prefix='/tracks')    # /tracks/...
    app.register_blueprint(auth_bp,     url_prefix='/auth')      # /auth/...
    app.register_blueprint(api_bp,      url_prefix='/api')       # /api/...
    app.register_blueprint(standings_bp,url_prefix='/standings') # /standings/...
    app.register_blueprint(profile_bp,  url_prefix='/profile')   # /profile/...


    #Create all database tables on startup if they don't already exist
    with app.app_context():
        db.create_all()

    # CLI commands for running scrapers from the command line without needing a separate script.


    @app.cli.command('scrape')
    @click.option(
        '--series',
        default=None,
        type=click.Choice([ 'imsa', 'gtwce', 'btcc']),
        help='Run only this series scraper. Omit to run all.',
    )
    @click.option(
        '--dry-run',
        is_flag=True,
        default=False,
        help='Scrape data but roll back all database changes.',
    )
    def scrape_command(series, dry_run):

        from scraper.imsa     import IMSAScraper
        from scraper.gt_world import GTWorldChallengeScraper
        from scraper.btcc     import BTCCScraper

        all_scrapers = {
            'imsa':   IMSAScraper,
            'gtwce':  GTWorldChallengeScraper,
            'btcc':   BTCCScraper,
        }

        # Determine which scrapers to run
        if series:
            to_run = {series: all_scrapers[series]}
        else:
            to_run = all_scrapers

        if dry_run:
            click.echo('DRY RUN — no changes will be written to the database.')

        click.echo(f'Running {len(to_run)} scraper(s): {", ".join(to_run.keys())}')

        results = {}
        for name, scraper_class in to_run.items():
            click.echo(f'\n{"─" * 50}')
            click.echo(f'Starting: {name.upper()}')
            click.echo(f'{"─" * 50}')

            scraper = scraper_class(db.session)

            if dry_run:
                #Patch commit to rollback instead of saving
                original_commit = scraper.commit
                def dry_commit():
                    click.echo('[DRY RUN] Rolling back instead of committing.')
                    db.session.rollback()
                scraper.commit = dry_commit

            try:
                scraper.run()
                results[name] = True
            except Exception as e:
                app.logger.error(f'Scraper {name} failed: {e}', exc_info=True)
                db.session.rollback()
                results[name] = False

        #Summary
        click.echo(f'\n{"=" * 50}')
        click.echo('RESULTS:')
        for name, ok in results.items():
            icon = '✓' if ok else '✗'
            click.echo(f'  {icon}  {name}: {"OK" if ok else "FAILED"}')

        failed = [n for n, ok in results.items() if not ok]
        if failed:
            raise SystemExit(1)

    return app


# Create app instance
app = create_app()

# Run the app if this script is executed directly
if __name__ == '__main__':
    app.run(debug=False)
