// Wait for the HTML to be fully parsed before running any DOM queries.
document.addEventListener('DOMContentLoaded', () => {

  //Mobile navbar toggle
  const toggle = document.querySelector('.menu-toggle');
  const inner  = document.querySelector('.navbar-inner');

  if (toggle && inner) {
    toggle.addEventListener('click', () => {
      inner.classList.toggle('open');   
    });
  }


  //Search Dropdown
  const searchInput    = document.getElementById('navbar-search');
  const searchDropdown = document.getElementById('search-dropdown');

  if (searchInput && searchDropdown) {

    let debounceTimer;

    searchInput.addEventListener('input', () => {
      //wait after user stops typing before sending request. 
      clearTimeout(debounceTimer);

      const q = searchInput.value.trim();

      //Hide the dropdown if the search box is cleared
      if (!q) {
        searchDropdown.classList.remove('active');
        return;
      }

      debounceTimer = setTimeout(async () => {
        //Fetch matching results
        const res  = await fetch(`/search?q=${encodeURIComponent(q)}`);
        const data = await res.json();

        const all = [...data.series, ...data.tracks, ...data.events];

        //Hide dropdown if no results found
        if (!all.length) {
          searchDropdown.classList.remove('active');
          return;
        }

        //Build the dropdown HTML
        let html = '';

        if (data.series.length) {
          html += `<div class="search-group-label">Series</div>`;
          data.series.forEach(r => {
            //onclick navigates to the series page
            html += `<div class="search-item" onclick="location.href='/series/${r.id}'">
              <span class="type-badge series">S</span>
              <span>${r.name}</span>
            </div>`;
          });
        }

        if (data.tracks.length) {
          html += `<div class="search-group-label">Circuits</div>`;
          data.tracks.forEach(r => {
            //onclick navigates to the track page
            html += `<div class="search-item" onclick="location.href='/tracks/${r.id}'">
              <span class="type-badge track">T</span>
              <span>${r.name}</span>
            </div>`;
          });
        }

        if (data.events.length) {
          html += `<div class="search-group-label">Events</div>`;
          data.events.forEach(r => {
            //onclick navigates to the event page
            html += `<div class="search-item" onclick="location.href='/events/${r.id}'">
              <span class="type-badge event">E</span>
              <span>${r.name}</span>
            </div>`;
          });
        }

        //Replace dropdown content and make it visible
        searchDropdown.innerHTML = html;
        searchDropdown.classList.add('active');

      }, 280); 
    });

    //Close the dropdown when user clicks outside it
    document.addEventListener('click', (e) => {
      const clickedOutside = !searchInput.contains(e.target) &&
                             !searchDropdown.contains(e.target);
      if (clickedOutside) {
        searchDropdown.classList.remove('active');
      }
    });
  }


  //Favourite toggle buttons
  document.querySelectorAll('.fav-btn').forEach(btn => {

    btn.addEventListener('click', async () => {
      const type     = btn.dataset.type;    //track or series
      const id       = btn.dataset.id;      
      const isActive = btn.classList.contains('active');

      //If currently saved remove otherwise add to favourites
      const method = isActive ? 'DELETE' : 'POST';

      try {
        const res = await fetch(`/api/favourites/${type}/${id}`, { method });

        if (res.ok) {
          //Toggle the 'active' CSS class to update the button appearance
          btn.classList.toggle('active');

          //Update the button label text
          const label = btn.querySelector('.fav-label');
          if (label) {
            label.textContent = btn.classList.contains('active') ? 'Saved' : 'Save';
          }

        } else if (res.status === 401) {
          //redirect to login page if user is not logged in
          window.location.href = '/auth/login';
        }

      } catch (err) {
        console.error('Favourite toggle failed:', err);
      }
    });
  });

});
