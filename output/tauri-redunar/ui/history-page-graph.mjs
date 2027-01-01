import {
  historyTimeline, historyDuration, historySelection, historySeries, historyScale,
  historyMetrics, historyTime, historyKeyboardTime,
} from './history-timeline.mjs';

const colors = ['#ef4e59', '#69c5ef', '#e2b765', '#b39aff'];
const groups = [
  ['FPS', ['fps']], ['Frame time', ['frameTime']],
  ['CPU', ['cpuTemperature', 'cpuUtilization']], ['GPU', ['gpuTemperature', 'gpuUtilization']],
];

function format(value, key) {
  if (!Number.isFinite(value)) return '—';
  if (key.endsWith('Utilization')) return Number(value.toFixed(4)) + '%';
  if (key === 'frameTime') return value.toFixed(1) + ' ms';
  return Number(value.toFixed(1)) + (key === 'fps' ? ' FPS' : ' °C');
}

export function graphData(sessions, metric) {
  const timelines = sessions.map(historyTimeline);
  const duration = historyDuration(sessions[0], timelines[0].samples);
  const keys = historyMetrics[metric].series;
  const lines = timelines.flatMap(({samples}, index) => keys.map(([key, name], device) => ({
    index, key, color: colors[index + device * 2],
    dashed: index === 1 && keys.length > 1,
    label: [keys.length > 1 && name, sessions.length > 1 && sessions[index].stamp].filter(Boolean).join(' · '),
    segments: historySeries(samples.filter(sample => sample.elapsed <= duration), key),
  })));
  const scale = historyScale(lines.flatMap(line => line.segments.flatMap(points => points.map(p => p.value))), metric);
  return {timelines, duration, lines, scale};
}

export function graphPoint({timelines, duration}, seconds) {
  const selected = historySelection(timelines[0].samples, seconds, duration);
  // A nearby comparison reading may belong to a different moment, especially
  // when the journal has reduced the sampling frequency of a long session.
  const readings = timelines.map(({samples}, index) => {
    if (!index) return selected.sample;
    const peer = historySelection(samples, selected.seconds, duration);
    return Math.abs(peer.seconds - selected.seconds) < 1e-9 ? peer.sample : null;
  });
  return {seconds: selected.seconds, readings};
}

export function graphPlot({duration, lines, scale}, width, height) {
  const ticks = scale?.ticks.map(value => value.toFixed(scale.digits) +
    (scale.unit === '°C' ? '°' : scale.unit === '%' ? '%' : '')) ?? [];
  const left = Math.max(35, ...ticks.map(text => text.length * 7 + 9));
  const right = Math.max(left + 1, width - 12), bottom = height - 24;
  const x = t => left + t / (duration || 1) * (right - left);
  const y = v => 13 + (scale.ceiling - v) / (scale.ceiling - scale.floor) * (bottom - 13);
  const label = (x, y, text, anchor = 'end') =>
    `<text x="${x}" y="${y}" text-anchor="${anchor}" fill="#99999f" font-size="10">${text}</text>`;
  let svg = '<defs><linearGradient id="session-shade" x2="0" y2="1"><stop stop-color="#ef4e59" stop-opacity=".19"/><stop offset="1" stop-color="#ef4e59" stop-opacity=".01"/></linearGradient></defs>';
  if (!scale) svg += label(width / 2, height / 2, 'No readings for this metric', 'middle');
  else scale.ticks.forEach((v, i) => {
    svg += `<path d="M${left} ${y(v)}H${right}" stroke="#2b2b2d"/>` + label(left - 8, y(v) + 4, ticks[i]);
  });
  const count = Math.min(width < 500 ? 3 : 6, Math.floor(duration) || 1);
  for (let i = 0; i <= count; i++) {
    const time = i === count ? duration : Math.round(duration * i / count);
    svg += label(x(time), height - 3, historyTime(time), !i ? 'start' : i === count ? 'end' : 'middle');
    if (!duration) break;
  }
  for (const line of lines) {
    for (const segment of line.segments) {
      const first = x(segment[0].x);
      if (segment.length === 1) {
        svg += `<circle cx="${first}" cy="${y(segment[0].value)}" r="3" fill="${line.color}"/>`;
        continue;
      }
      const path = 'M' + segment.map(p => x(p.x).toFixed(2) + ' ' + y(p.value).toFixed(2)).join('L');
      if (lines.length === 1) svg += `<path d="${path}L${x(segment.at(-1).x)} ${bottom}H${first}Z" fill="url(#session-shade)"/>`;
      svg += `<path d="${path}" stroke="${line.color}" stroke-width="1.6" fill="none" stroke-linejoin="round" ${line.dashed ? 'stroke-dasharray="5 3"' : ''}/>`;
    }
  }
  return {svg, x, y, left, right, bottom};
}

function cursorMarkup(lines, {x, y, right, bottom}, {seconds, readings}) {
  const pos = x(seconds);
  let dots = '', tips = '', count = 0;
  for (const {index, key, color} of lines) {
    const value = readings[index]?.[key];
    if (!Number.isFinite(value)) continue;
    dots += `<circle cx="${pos}" cy="${y(value)}" r="4" fill="#111" stroke="${color}" stroke-width="2"/>`;
    tips += `<text x="10" y="${21 + 19 * count++}" font-size="12" fill="${color}">${format(value, key)}</text>`;
  }
  const tx = pos > right - 112 ? Math.max(0, pos - 109) : pos + 9;
  return `<path d="M${pos} 10V${bottom}" stroke="#bbb" stroke-dasharray="3 4"/>${dots}` +
    (count ? `<g transform="translate(${tx},14)"><rect width="100" height="${count * 19 + 12}" rx="8" fill="#1e1e20" stroke="#424245"/>${tips}</g>` : '');
}

export function mountGraph(root, sessions, state, signal) {
  const q = selector => root.querySelector(selector);
  const svg = q('.hp-chart'), slider = q('input[type=range]'), pin = q('.hp-pin');
  let data, plot, cursor, current;
  function point(seconds) {
    const selected = graphPoint(data, seconds);
    current = selected.seconds;
    const time = historyTime(current);
    slider.value = current;
    slider.style.setProperty('--range-fill', current / (data.duration || 1) * 100 + '%');
    slider.setAttribute('aria-valuetext', time);
    pin.setAttribute('aria-pressed', state.pinned);
    pin.title = state.pinned ? 'Release time' : 'Pin time';
    pin.setAttribute('aria-label', pin.title + ' ' + time);
    q('output').textContent = time;
    cursor.innerHTML = cursorMarkup(data.lines, plot, selected);
    q('.hp-now').innerHTML = groups.map(([name, keys]) => {
      const value = sample => keys.map(key => format(sample?.[key], key)).join(' / ');
      return `<div><span>${name}</span><b>${value(selected.readings[0])}</b>` +
        (sessions.length > 1 ? `<small>${value(selected.readings[1])}</small>` : '') + '</div>';
    }).join('');
    q('.hp-status').textContent = selected.readings[0] ? '' : 'No reading was saved at this time.';
  }
  function draw() {
    if (signal.aborted) return;
    plot = graphPlot(data, svg.clientWidth, svg.clientHeight);
    svg.innerHTML = plot.svg + '<g></g>';
    cursor = svg.lastElementChild;
    const active = q('[data-plot-metric][aria-pressed=true]');
    const bar = q('.hp-group i');
    bar.style.left = active.offsetLeft + 10 + 'px';
    bar.style.width = active.offsetWidth - 20 + 'px';
    point(state.time);
  }
  function changeMetric(metric) {
    state.metric = metric;
    data = graphData(sessions, metric);
    state.time ??= data.timelines[0].samples.at(-1)?.elapsed ?? 0;
    slider.max = data.duration;
    pin.disabled = slider.disabled = !data.duration || !data.timelines.some(t => t.samples.length);
    for (const button of root.querySelectorAll('[data-plot-metric]')) {
      button.setAttribute('aria-pressed', button.dataset.plotMetric === metric);
    }
    const legend = q('.hp-legend');
    legend.replaceChildren();
    for (const line of data.lines) {
      if (!line.label) continue;
      const item = document.createElement('span'), swatch = document.createElement('i');
      swatch.style.borderColor = line.color;
      if (line.dashed) swatch.style.borderTopStyle = 'dashed';
      item.append(swatch, line.label);
      legend.append(item);
    }
    draw();
  }
  function lock(value, seconds = current) {
    state.pinned = value;
    point(seconds);
    state.time = current;
  }
  const hoverTime = event => (event.clientX - svg.getBoundingClientRect().left - plot.left) /
    (plot.right - plot.left) * data.duration;
  const listen = (element, type, handle) => element.addEventListener(type, handle, {signal});
  listen(svg, 'pointermove', event => {
    if (!state.pinned && event.pointerType !== 'touch') point(hoverTime(event));
  });
  listen(svg, 'pointerleave', () => { if (!state.pinned) point(state.time); });
  listen(svg, 'click', event => {
    if (slider.disabled) return;
    slider.focus({preventScroll:true});
    const {seconds} = graphPoint(data, hoverTime(event));
    lock(!state.pinned || seconds !== current, seconds);
  });
  listen(pin, 'click', () => lock(!state.pinned));
  listen(slider, 'input', () => lock(true, Number(slider.value)));
  listen(slider, 'keydown', event => {
    const next = historyKeyboardTime(data.timelines[0].samples, current, event.key, data.duration);
    if (next === null) return;
    event.preventDefault();
    lock(true, next);
  });
  listen(document, 'keydown', event => {
    if (event.key === 'Escape' && state.pinned && !event.defaultPrevented && !document.querySelector('dialog[open]')) lock(false);
  });
  for (const button of root.querySelectorAll('[data-plot-metric]')) {
    listen(button, 'click', () => changeMetric(button.dataset.plotMetric));
  }
  changeMetric(state.metric);
  const observer = new ResizeObserver(draw);
  observer.observe(svg);
  // A font swap can change tab widths without resizing the plot.
  observer.observe(q('.hp-group'));
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  const syncMotion = () => {
    const marker = q('.hp-group i');
    marker.style.transition = motion.matches ? 'none' : '';
    if (motion.matches) for (const animation of marker.getAnimations()) animation.finish();
  };
  listen(motion, 'change', syncMotion);
  syncMotion();
  signal.addEventListener('abort', () => observer.disconnect(), {once:true});
}
