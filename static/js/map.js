(function () {

  //Read the track data 
  const tracksData = window.TRACKS_DATA || [];


  //Initialise the Leaflet map 
  const map = L.map('map-container', {
    center: [25, 10], 
    zoom: 3,
    zoomControl: true,
  });

// Base map without labels
L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_nolabels/{z}/{x}/{y}{r}.png', {
  attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors, ' +
               '© <a href="https://carto.com/">CARTO</a>',
  subdomains: 'abcd',
  maxZoom: 18,
}).addTo(map);

// Dedicated pane for labels so we can apply a filter to them only
map.createPane('labels');
map.getPane('labels').style.zIndex = 650;
map.getPane('labels').style.pointerEvents = 'none';

// Labels layer, brightened via CSS filter
L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_only_labels/{z}/{x}/{y}{r}.png', {
  pane: 'labels',
  subdomains: 'abcd',
  maxZoom: 18,
}).addTo(map);

  /**
   * Create a custom SVG teardrop pin icon.
   * @param {string} color - CSS colour for the pin
   * @returns {L.DivIcon} - Leaflet icon instance
   */
  function makeIcon(color = '#e8282a') {
    return L.divIcon({
      className: '',   //prevent Leaflet's default blue icon styles
      html: `<svg width="24" height="32" viewBox="0 0 24 32" xmlns="http://www.w3.org/2000/svg">
        <!-- Teardrop pin shape -->
        <path d="M12 0C5.373 0 0 5.373 0 12c0 9 12 20 12 20s12-11 12-20C24 5.373 18.627 0 12 0z" fill="${color}"/>
        <!-- White dot in the centre -->
        <circle cx="12" cy="12" r="5" fill="white"/>
      </svg>`,
      iconSize:    [24, 32],   
      iconAnchor:  [12, 32],   
      popupAnchor: [0, -34],   
    });
  }


  //Marker clustering

  const markers = L.markerClusterGroup({
    showCoverageOnHover: false,   
    maxClusterRadius: 60,          

    // Custom cluster icon
    iconCreateFunction: function (cluster) {
      const count = cluster.getChildCount();  
      return L.divIcon({
        className: '',
        html: `<div style="
          background: #e8282a;
          color: #fff;
          width: 36px;
          height: 36px;
          border-radius: 50%;
          display: flex;
          align-items: center;
          justify-content: center;
          font-family: 'Barlow Condensed', sans-serif;
          font-size: 14px;
          font-weight: 900;
          border: 2px solid rgba(255,255,255,0.3);
          box-shadow: 0 2px 8px rgba(0,0,0,0.4);
        ">${count}</div>`,
        iconSize:   [36, 36],
        iconAnchor: [18, 18],
      });
    }
  });


  //Create a marker for every circuit
  const allMarkers = {};

  tracksData.forEach(track => {
    
    const marker = L.marker([track.lat, track.lng], { icon: makeIcon() });

    //Build the popup
    const gradeHtml = track.fia_grade
      ? `<span style="font-family:monospace;font-size:10px;background:#e8282a20;color:#e8282a;
                      padding:2px 6px;border-radius:2px;margin-left:6px;">FIA ${track.fia_grade}</span>`
      : '';

    marker.bindPopup(`
      <div class="track-popup">
        <h3>${track.name}${gradeHtml}</h3>
        <div class="popup-meta">
          Lat ${track.lat.toFixed(4)}, Lng ${track.lng.toFixed(4)}
        </div>
        <a href="/tracks/${track.id}">View Circuit →</a>
      </div>
    `, { maxWidth: 260 });

    //Add marker to the cluster group 
    markers.addLayer(marker);

    //Store reference for filtering
    allMarkers[track.id] = { marker, data: track };
  });

  //Add cluster group to the map
  map.addLayer(markers);


  //Search and FIA Grade filtering 
  const searchEl   = document.getElementById('map-search');
  const fiaChips   = document.querySelectorAll('.fia-chip');
  let activeGrades = new Set();  



  function filterMarkers() {
    const q = searchEl ? searchEl.value.toLowerCase() : '';

    // Remove all markers from cluster group
    markers.clearLayers();

    //add markers that pass both filters
    Object.values(allMarkers).forEach(({ marker, data }) => {
      const matchSearch = !q || data.name.toLowerCase().includes(q);
      const matchGrade  = !activeGrades.size ||  
                          (data.fia_grade && activeGrades.has(data.fia_grade));

      if (matchSearch && matchGrade) {
        markers.addLayer(marker);
      }
    });
  }

  //Re-filter as the user types in the search box
  if (searchEl) {
    searchEl.addEventListener('input', filterMarkers);
  }

  //Toggle FIA grade filter chips
  fiaChips.forEach(chip => {
    chip.addEventListener('click', () => {
      const grade = chip.dataset.grade;

      chip.classList.toggle('active');

      //Update the activeGrades set
      if (activeGrades.has(grade)) {
        activeGrades.delete(grade);
      } else {
        activeGrades.add(grade);
      }

      filterMarkers();
    });
  });


  //Geolocation
  const geoBtn = document.getElementById('geo-btn');

  if (geoBtn) {
    geoBtn.addEventListener('click', () => {
      if (!navigator.geolocation) {
        alert('Geolocation is not supported by your browser.');
        return;
      }

      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const { latitude: lat, longitude: lng } = pos.coords;

          //Centre the map on the user's location
          map.setView([lat, lng], 8);

          // Calculate distance to every circuit
          const withDist = tracksData.map(t => ({
            ...t,
            dist: Math.hypot(t.lat - lat, t.lng - lng)  //Pythagorean distance
          })).sort((a, b) => a.dist - b.dist)             //Sort nearest first
            .slice(0, 3);                                 //Keep nearest 3

          //Highlight the 3 nearest circuits
          withDist.forEach(t => {
            if (allMarkers[t.id]) {
              allMarkers[t.id].marker.setIcon(makeIcon('#ff6b35'));
              allMarkers[t.id].marker.openPopup();
            }
          });
        },
        () => {
          //User denied location access or location unavailable
          alert('Location access was denied or unavailable.');
        }
      );
    });
  }

})();
