
(function () {

  // month/year currently displayed
  let currentYear  = new Date().getFullYear();
  let currentMonth = new Date().getMonth(); 

  //Month names for the header display
  const monthNames = [
    'January', 'February', 'March', 'April', 'May', 'June',
    'July', 'August', 'September', 'October', 'November', 'December'
  ];

  // DOM element references
  const titleEl = document.getElementById('cal-month-title');   // "June 2025" heading
  const gridEl  = document.getElementById('cal-days');           // The day cells container
  const panelEl = document.getElementById('day-events-panel');   // Right sidebar events list


  //reads which series checkboxes are ticked - returns an array of SeriesID integers
  function getCheckedSeries() {
    return [...document.querySelectorAll('.series-filter-item input:checked')]
      .map(cb => parseInt(cb.value));
  }


  // fetches events and redraws the calendar grid
  async function render() {
    // Update the month heading
    titleEl.textContent = `${monthNames[currentMonth]} ${currentYear}`;

    //Build query string
    const seriesIds = getCheckedSeries();
    const params    = seriesIds.length
      ? '?' + seriesIds.map(id => `series=${id}`).join('&')
      : '';

    //Fetch events for this month
    const res  = await fetch(`/api/events/month/${currentYear}/${currentMonth + 1}${params}`);
    const evts = await res.json();

    //Group events by date string
    const byDate = {};
    evts.forEach(e => {
      if (!byDate[e.date]) byDate[e.date] = [];
      byDate[e.date].push(e);
    });

    // Build the grid 

    //Find the day of week for the 1st of the month
    const firstDay = new Date(currentYear, currentMonth, 1).getDay();
    //Convert to Monday-first offset
    const offset = (firstDay + 6) % 7;

    //Total days in this month
    const daysInMonth = new Date(currentYear, currentMonth + 1, 0).getDate();

    //Today's date as YYYY-MM-DD string
    const today    = new Date();
    const todayStr = `${today.getFullYear()}-${String(today.getMonth()+1).padStart(2,'0')}-${String(today.getDate()).padStart(2,'0')}`;

    let html = '';

    //Fill empty cells before the 1st
    for (let i = 0; i < offset; i++) {
      html += `<div class="cal-day empty"></div>`;
    }

    //Render one cell per day of the month
    for (let d = 1; d <= daysInMonth; d++) {
      const dateStr = `${currentYear}-${String(currentMonth+1).padStart(2,'0')}-${String(d).padStart(2,'0')}`;
      const dayEvts = byDate[dateStr] || [];
      const isToday = dateStr === todayStr;
      const hasEvts = dayEvts.length > 0;

      html += `<div class="cal-day ${isToday ? 'today' : ''} ${hasEvts ? 'has-events' : ''}"
                    data-date="${dateStr}"
                    onclick="showDayEvents('${dateStr}')">
        <div class="day-num">${d}</div>
        ${dayEvts.slice(0, 2).map(e =>
          //Show up to 2 event dots per cell; more are hidden on desktop, shown as a count badge on mobile
          `<div class="cal-event-dot" title="${e.name}">${e.series}</div>`
        ).join('')}
        ${dayEvts.length > 2
          ? `<div class="cal-event-dot">+${dayEvts.length - 2} more</div>`
          : ''}
      </div>`;
    }

    gridEl.innerHTML = html;
  }


  //populates the sidebar panel with events for a clicked day.
  window.showDayEvents = async function(dateStr) {
    const seriesIds = getCheckedSeries();
    const params    = seriesIds.length
      ? '?' + seriesIds.map(id => `series=${id}`).join('&')
      : '';

    const res  = await fetch(`/api/events/month/${currentYear}/${currentMonth + 1}${params}`);
    const all  = await res.json();

    //Filter to only the clicked day
    const evts = all.filter(e => e.date === dateStr);

    if (!panelEl) return;

    if (!evts.length) {
      panelEl.innerHTML = `<p class="text-muted" style="font-size:13px;padding:16px 20px;">No events on this day.</p>`;
      return;
    }

    //Format the date for the panel header
    const d     = new Date(dateStr + 'T00:00:00');
    const label = d.toLocaleDateString('en-GB', {
      weekday: 'long', day: 'numeric', month: 'long'
    });

    let html = `<div style="padding:16px 20px 8px;border-bottom:1px solid var(--border)">
      <div class="section-title">${label}</div>
    </div>`;

    evts.forEach(e => {
      // ormat event time
      const time = e.datetime
        ? new Date(e.datetime).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })
        : '';

      //Each event is a clickable row linking to its detail page
      html += `<a href="/events/${e.id}" class="event-row">
        <div class="event-info">
          <div class="event-name">${e.name}</div>
          <div class="event-meta">${e.series} · ${e.track}${time ? ' · ' + time : ''}</div>
        </div>
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M5 12h14M12 5l7 7-7 7"/>
        </svg>
      </a>`;
    });

    panelEl.innerHTML = html;
  };


  //Month navigation buttons
  document.getElementById('cal-prev').addEventListener('click', () => {
    currentMonth--;
    if (currentMonth < 0) {
      currentMonth = 11;   //Wrap back to December
      currentYear--;
    }
    render();
  });

  document.getElementById('cal-next').addEventListener('click', () => {
    currentMonth++;
    if (currentMonth > 11) {
      currentMonth = 0;    //Wrap forward to January
      currentYear++;
    }
    render();
  });

  //Series filter checkboxes
  // Re-render whenever a checkbox is toggled
  document.querySelectorAll('.series-filter-item input').forEach(cb => {
    cb.addEventListener('change', render);
  });

  //Initial render on page load
  render();

})(); // End IIFE
