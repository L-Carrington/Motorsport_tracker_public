# Motorsport_tracker
The Motosports Events Tracker is a web application designed to aggregate and present event information from various series. The platform enables users to view data including schedules, standings, results, weather and circuit data in one place. This provides a better solution to existing options for motorsport fans because it means that they do not have to visit multiple different websites or apps to keep track of their favourite series


Motorsports event data is scraped from the website for each supported series and stored in the database. The scraper is run each day using a cron job to ensure the data is up to date. The data is then presented to users through different pages allowing them to eaasily navigate to find the data that they want to view. Users can also create an account which allows them to track their favourite tracks and circuits to view their upcoming events.

The website is hosted using render and is accessible at - https://motorsport-tracker-18lq.onrender.com/
(Due to the limitations of Render's free tier the instance is spun down with inactivity which can delay requests)
