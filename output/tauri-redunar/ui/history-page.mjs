import {loadGameArtwork} from './game-artwork.js';
import {enhancePrecisionSelects} from './precision-selects.js';
import {escapeHtml as escape, filterSessions} from './workspace-state.mjs';
import {mountGraph} from './history-page-graph.mjs';

const option = (value, label, active) =>
  `<option value="${escape(value)}"${active === value ? ' selected' : ''}>${escape(label)}</option>`;
const clear = '<button class="hp-clear">Clear filters</button>';
const metrics = [['fps','FPS'], ['frame-time','Frame time'], ['temperature','Temperatures'], ['utilization','Usage']];
const dates = [['all','Any date'], ['1','Today'], ['7','Past week'], ['30','Past month']];

function datedSessions(sessions) {
  const today = new Date(), yesterday = new Date(today);
  yesterday.setDate(today.getDate() - 1);
  return sessions.map((session, index) => {
    const date = new Date(session.started_unix * 1000);
    const day = date.toDateString() === today.toDateString() ? 'Today' :
      date.toDateString() === yesterday.toDateString() ? 'Yesterday' :
      date.toLocaleDateString(undefined, {day:'numeric', month:'short', year:date.getFullYear() === today.getFullYear() ? undefined : 'numeric'});
    return {...session, index, day, stamp:day + ' · ' + session.time};
  });
}

function lengthText(seconds) {
  if (!Number.isFinite(seconds)) return '—';
  if (seconds < 60) return seconds + ' s';
  return Math.floor(seconds / 60) + ' min' + (seconds % 60 ? ' ' + seconds % 60 + ' s' : '');
}

function delta(value, other, unit) {
  if (!Number.isFinite(value) || !Number.isFinite(other)) return '—';
  const difference = value - other;
  const amount = unit ? Number(Math.abs(difference).toFixed(1)) + unit : lengthText(Math.abs(difference));
  return (difference > 0 ? '+' : difference < 0 ? '−' : '') + amount;
}

function summary(session, peer) {
  const stats = [
    ['Average FPS', 'averageFps', session.fps], ['Duration', 'duration_seconds', lengthText(session.duration_seconds)],
    ['1% low', 'onePercentLowFps', session.low], ['0.1% low', 'pointOnePercentLowFps', session.lowest],
  ];
  return `<section class="hp-panel hp-summary">
    <div class="hp-hero" data-art-index="${session.index}" aria-hidden="true"></div>
    <div class="hp-title"><h2>${escape(session.game)}</h2><p title="${escape(session.date)}">${escape(session.stamp)}</p></div>
    <div class="hp-stats">${stats.map(([label, key, value]) =>
      `<div class="hp-stat"><span>${label}</span><b>${escape(value)}</b>${peer ?
        `<em title="Selected session minus comparison">${delta(session[key], peer[key], key === 'duration_seconds' ? '' : ' FPS')}</em>` : ''}</div>`
    ).join('')}</div>
  </section>`;
}

function graph(session, peers, peer) {
  const legacy = s => !s.timeline.length && s.frames.length > 0;
  return `<section class="hp-panel hp-graph">
    <div class="hp-between hp-graphhead"><h2>Performance</h2>
      <div class="hp-pick"><select id="session-peer" aria-label="Compare session" ${peers.length ? '' : 'disabled'}>
        <option value="">Compare session</option>
        ${peers.map(s => option(s.index, s.stamp + ' · ' + lengthText(s.duration_seconds), peer?.index)).join('')}
      </select></div>
    </div>
    <div class="hp-between hp-rowtools">
      <div class="hp-group" role="group" aria-label="History chart metric">
        ${metrics.map(([key, label]) => `<button data-plot-metric="${key}">${label}</button>`).join('')}<i></i>
      </div>
      <div class="hp-legend"></div>
    </div>
    <div class="hp-plot" title="Click to pin a time. Press Escape to release it."><svg class="hp-chart" aria-hidden="true"></svg></div>
    <div class="hp-time">
      <button class="hp-pin" aria-label="Pin time" aria-pressed="false">
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" aria-hidden="true"><path d="m12 3 9 9-4 1-4 5-7-7 5-4zM9 15l-6 6"/></svg><output></output>
      </button>
      <input id="session-time" type="range" min="0" step="any" aria-label="Session time" title="Drag or use the arrow keys">
    </div>
    <div class="hp-now" role="group" aria-label="Selected readings"></div>
    <p class="hp-status"></p>
    ${[session, peer].filter(s => s && legacy(s)).map(s =>
      `<p>${peer ? escape(s.stamp) + ' · ' : ''}Calculated from saved frame times. This older session has no temperature or usage readings.</p>`
    ).join('')}
    ${peer ? `<p>Average frame time difference ${delta(session.averageFrameTime, peer.averageFrameTime, ' ms')}</p>` : ''}
  </section>`;
}

export function createHistoryPage({icon, call, refreshButtonContent}) {
  const filters = {game:'', date:'all', search:''};
  const state = {metric:'fps', time:null, pinned:false};
  let rows = [], loaded, error, selectedId, peerId, scroll = 0;
  let selected, peer, root, controller, graphController, artwork;

  function select(id) {
    if (selectedId === id) return;
    selectedId = id;
    peerId = null;
    state.time = null;
    state.pinned = false;
  }

  function visibleRows() {
    const term = filters.search.trim().toLowerCase();
    return filterSessions(rows, {date:filters.date, game:'all', search:''}).filter(s =>
      (!filters.game || s.game === filters.game) &&
      [s.game, s.stamp, s.date].join(' ').toLowerCase().includes(term));
  }

  function list(visible) {
    if (visible.length && !visible.some(s => s.id === selectedId)) select(visible[0].id);
    let previous;
    return visible.map(s => {
      const heading = previous === s.day ? '' : `<h3>${escape(s.day)}</h3>`;
      previous = s.day;
      const initials = s.game.trim().split(/\s+/).slice(0, 3).map(word => Array.from(word)[0]).join('');
      return `${heading}<button class="hp-row" data-session-index="${s.index}" aria-pressed="${s.id === selectedId}">
        <span class="hp-poster" aria-hidden="true" data-art-index="${s.index}">${escape(initials)}</span>
        <span class="hp-copy"><strong>${escape(s.game)}</strong><small><span>${escape(s.time)} · ${lengthText(s.duration_seconds)}</span><b>${escape(s.fps)} FPS</b></small></span>
      </button>`;
    }).join('');
  }

  function detail(visible) {
    selected = visible.find(s => s.id === selectedId);
    if (!selected) {
      const title = error ? 'Couldn’t load history' : !loaded ? 'Loading sessions…' : rows.length ? 'No matching sessions' : 'No saved sessions yet';
      const note = error || (!loaded ? '' : rows.length ? 'Try a different search or clear your filters.' :
        'Play a game from your library or a game set up in Steam. Sessions appear here when they end.');
      const action = error ? '<button class="button" data-action="reload-history">Try again</button>' :
        !loaded ? '' : rows.length ? clear : '<a class="button" href="#library">Open Library</a>';
      return `<section class="hp-panel hp-empty"><h2>${title}</h2>${note ? `<p>${escape(note)}</p>` : ''}${action}</section>`;
    }
    const peers = rows.filter(s => s.game === selected.game && s.id !== selected.id);
    peer = peers.find(s => s.id === peerId);
    if (!peer) peerId = null;
    return summary(selected, peer) + graph(selected, peers, peer);
  }

  function results(visible) {
    return filters.search || filters.game || filters.date !== 'all'
      ? `<small>${visible.length} of ${rows.length} ${rows.length === 1 ? 'session' : 'sessions'}</small>${clear}` : '';
  }

  function markup(sessions, status) {
    dispose();
    ({loaded, error} = status);
    rows = loaded && !error ? datedSessions(sessions) : [];
    const games = [...new Set(rows.map(s => s.game))].sort();
    if (loaded && !error && !games.includes(filters.game)) filters.game = '';
    const visible = visibleRows();
    return `<div class="history-page"><h1>History</h1><div class="hp-layout">
      <aside class="hp-panel" aria-label="Saved sessions">
        <div class="hp-between"><h2>Sessions</h2><button class="hp-square" data-action="reload-history" data-refresh-key="history" aria-label="Refresh history" title="Refresh history">${refreshButtonContent('history')}</button></div>
        <label class="hp-search">${icon('search')}<input id="session-search" type="search" aria-label="Find a session" placeholder="Find a session" value="${escape(filters.search)}"></label>
        <div class="hp-filters">
          <div class="hp-pick"><select id="session-game" aria-label="Filter by game"><option value="">All games</option>${games.map(g => option(g, g, filters.game)).join('')}</select></div>
          <div class="hp-pick"><select id="session-date" aria-label="Filter by date">${dates.map(([value, name]) => option(value, name, filters.date)).join('')}</select></div>
        </div>
        <div class="hp-between hp-results" aria-live="polite">${results(visible)}</div>
        <div class="hp-sessions">${list(visible)}</div>
      </aside>
      <div class="hp-right">${detail(visible)}</div>
    </div></div>`;
  }

  function paint() {
    if (!artwork) return;
    for (const node of root.querySelectorAll('[data-art-index]')) {
      const id = artwork.get(rows[node.dataset.artIndex].game);
      if (id) node.dataset[node.classList.contains('hp-hero') ? 'banner' : 'poster'] = id;
    }
    loadGameArtwork(root.parentElement, call);
  }

  function bindDetail() {
    graphController?.abort();
    enhancePrecisionSelects(root);
    paint();
    if (!selected) return;
    graphController = new AbortController();
    mountGraph(root, peer ? [selected, peer] : [selected], state, graphController.signal);
  }

  function update(filtersChanged) {
    const visible = visibleRows();
    if (filtersChanged) {
      root.querySelector('.hp-results').innerHTML = results(visible);
      const rail = root.querySelector('.hp-sessions');
      rail.innerHTML = list(visible);
      rail.scrollTop = 0;
      // Filtering often changes only the rail. Keep the plot and slider
      // mounted while the selected session is still visible.
      if (selected && selected.id === selectedId && visible.length) {
        enhancePrecisionSelects(root);
        paint();
        return;
      }
    } else {
      for (const row of root.querySelectorAll('[data-session-index]')) {
        row.setAttribute('aria-pressed', rows[row.dataset.sessionIndex].id === selectedId);
      }
    }
    root.querySelector('.hp-right').innerHTML = detail(visible);
    bindDetail();
  }

  function mount(workspace) {
    root = workspace.querySelector('.history-page');
    if (!root) return;
    controller = new AbortController();
    const {signal} = controller;
    const search = root.querySelector('#session-search');
    root.addEventListener('click', event => {
      const row = event.target.closest('[data-session-index]');
      if (row && rows[row.dataset.sessionIndex].id !== selectedId) {
        select(rows[row.dataset.sessionIndex].id);
        update(false);
      } else if (event.target.closest('.hp-clear')) {
        filters.search = search.value = '';
        filters.game = root.querySelector('#session-game').value = '';
        filters.date = root.querySelector('#session-date').value = 'all';
        update(true);
        search.focus();
      }
    }, {signal});
    search.addEventListener('input', () => {
      filters.search = search.value;
      update(true);
    }, {signal});
    root.addEventListener('change', ({target}) => {
      if (target.id === 'session-game') filters.game = target.value;
      else if (target.id === 'session-date') filters.date = target.value;
      else if (target.id === 'session-peer') peerId = target.value ? rows[target.value]?.id : null;
      else return;
      update(target.id !== 'session-peer');
    }, {signal});
    bindDetail();
    root.querySelector('.hp-sessions').scrollTop = scroll;
    if (rows.length) call('catalog_games').then(games => {
      if (signal.aborted || !Array.isArray(games)) return;
      // The journal only stores a name. Never infer identity from a partial
      // match or choose between catalog entries with the same name.
      artwork = new Map();
      for (const game of games) artwork.set(game.name, artwork.has(game.name) ? null : game.id);
      paint();
    }).catch(() => {}); // Artwork is optional. Keep the initials on failure.
  }

  function dispose() {
    if (root) scroll = root.querySelector('.hp-sessions').scrollTop;
    controller?.abort();
    graphController?.abort();
    root = artwork = selected = peer = controller = graphController = null;
    rows = [];
  }

  return {markup, mount, dispose};
}
