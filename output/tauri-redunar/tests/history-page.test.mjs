import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mapSessions} from '../ui/native-data.mjs';
import {graphData, graphPlot, graphPoint, mountGraph} from '../ui/history-page-graph.mjs';
import {icon} from '../ui/icons.mjs';
import {refreshButtonContent} from '../ui/refresh-feedback.mjs';

const sessions = mapSessions([
  {id:3, game:'A <B>', started_unix:300, duration_seconds:10, average_fps:null,
    timeline:[{elapsed_seconds:2, fps:60}, {elapsed_seconds:3}, {elapsed_seconds:4, fps:100}, {elapsed_seconds:5, fps:80}]},
  {id:2, game:'A <B>', started_unix:200, duration_seconds:14,
    timeline:[{elapsed_seconds:2, fps:52}, {elapsed_seconds:4, fps:0}, {elapsed_seconds:12, fps:600}]},
  {id:1, game:'Other', started_unix:100, duration_seconds:20, frame_intervals_ns:[16000000,18000000]},
]);

test('Comparison uses the same elapsed time and leaves missing observations blank', () => {
  const data = graphData(sessions.slice(0, 2), 'fps');
  assert.equal(data.duration, 10);
  assert.equal(data.scale.ceiling, 100);
  assert.deepEqual(graphPoint(data, 2).readings.map(s => s.fps), [60, 52]);
  assert.deepEqual(graphPoint(data, 3).readings, [sessions[0].timeline[1], null]);
  assert.equal(graphPoint(data, 4).readings[1].fps, 0);
  assert.deepEqual(graphPoint(data, 9).readings, [null, null]);
  const plot = graphPlot(data, 650, 200);
  assert.match(plot.svg, /<circle/);
  assert.doesNotMatch(plot.svg, /NaN|Infinity|undefined/);
  assert.equal(plot.x(10), plot.right);
});

test('Plot preserves gaps, isolated readings, legacy tails and absent metrics', () => {
  const data = graphData([sessions[0]], 'fps');
  assert.deepEqual(data.lines[0].segments.map(segment => segment.length), [1, 2]);
  assert.match(graphPlot(data, 520, 200).svg, /fill="url\(#session-shade\)"/);
  const legacy = graphData([sessions[2]], 'frame-time');
  assert.equal(graphPoint(legacy, 10).readings[0], null);
  assert.equal(graphPoint(legacy, 20).readings[0].frameTime, 18);
  const empty = graphData(mapSessions([{started_unix:0, duration_seconds:0}]), 'temperature');
  const plot = graphPlot(empty, 320, 170);
  assert.match(plot.svg, /No readings/);
  assert.doesNotMatch(plot.svg, /NaN|Infinity|undefined/);
});

function browser(t) {
  const globals = {
    document:Object.assign(new EventTarget(), {querySelector:() => null}),
    window:new EventTarget(), matchMedia:() => new EventTarget(),
    ResizeObserver:class {observe() {} disconnect() {}},
  };
  Object.assign(globalThis, globals);
  t.after(() => { for (const key of Object.keys(globals)) delete globalThis[key]; });
}

test('History renders normalized records, same-game choices, and distinct load states', async t => {
  browser(t);
  const {createHistoryPage} = await import('../ui/history-page.mjs');
  const page = createHistoryPage({icon, refreshButtonContent});
  const html = page.markup(sessions, {loaded:true});
  assert.match(html, /A &lt;B&gt;/);
  assert.match(html, /data-action="reload-history"/);
  assert.match(html, /Average FPS<\/span><b>—/);
  const options = html.split('id="session-peer"')[1].split('</select>')[0];
  assert.match(options, /value="1"/);
  assert.doesNotMatch(options, /value="[02]"/);
  assert.match(page.markup([sessions[2]], {loaded:true}), /Calculated from saved frame times/);
  assert.match(page.markup([], {loaded:false}), /Loading sessions/);
  assert.match(page.markup([], {loaded:true}), /No saved sessions/);
  const failed = page.markup(sessions, {loaded:true, error:'<error>'});
  assert.match(failed, /&lt;error&gt;/);
  assert.doesNotMatch(failed, /hp-row"/);
});

function controls() {
  const nodes = new Map();
  function node(selector) {
    if (!nodes.has(selector)) nodes.set(selector, Object.assign(new EventTarget(), {
      style:{setProperty() {}}, setAttribute(key, value) { this[key] = value; },
      lastElementChild:{}, clientHeight:200, clientWidth:547, dataset:{plotMetric:'fps'},
      getBoundingClientRect:() => ({left:0}), focus() {}, replaceChildren() {},
    }));
    return nodes.get(selector);
  }
  return node;
}

test('Hover is temporary, keyboard and clicks pin, Escape releases and disposal stops input', t => {
  browser(t);
  const node = controls();
  const state = {metric:'fps', pinned:false};
  const controller = new AbortController();
  mountGraph({querySelector:node, querySelectorAll:key => [node(key)]}, [sessions[0]], state, controller.signal);
  const svg = node('.hp-chart'), slider = node('input[type=range]');
  const emit = (target, type, fields) => target.dispatchEvent(Object.assign(new Event(type), fields));
  assert.equal(state.time, 5);
  emit(svg, 'pointermove', {clientX:135});
  assert.equal(slider.value, 2);
  emit(svg, 'pointerleave');
  assert.equal(slider.value, 5);
  emit(svg, 'click', {clientX:135});
  emit(svg, 'pointermove', {clientX:235});
  assert.equal(slider.value, 2);
  emit(slider, 'keydown', {key:'ArrowRight'});
  assert.equal(state.time, 3);
  assert.equal(state.pinned, true);
  emit(document, 'keydown', {key:'Escape'});
  assert.equal(state.pinned, false);
  controller.abort();
  emit(svg, 'click', {clientX:235});
  assert.equal(state.time, 3);
});

test('Refresh retains selection by ID, scroll and pin and skips ambiguous artwork', async t => {
  browser(t);
  const {createHistoryPage} = await import('../ui/history-page.mjs');
  const games = [{name:'A <B>', id:'1'}, {name:'A <B>', id:'2'}, {name:'Other', id:'3'}];
  const page = createHistoryPage({icon, refreshButtonContent, call:async () => games});
  const node = controls();
  const posters = [0, 1, 2].map(artIndex => ({dataset:{artIndex}, classList:{contains:() => false}}));
  const root = Object.assign(new EventTarget(), {
    querySelector:node,
    querySelectorAll:selector => selector === '[data-art-index]' ? posters :
      selector === '[data-plot-metric]' ? [node(selector)] : [],
    parentElement:{querySelectorAll:() => []},
  });
  const workspace = {querySelector:() => root};
  page.markup(sessions, {loaded:true});
  page.mount(workspace);
  await Promise.resolve();
  assert.deepEqual(posters.map(p => p.dataset.poster), [undefined, undefined, '3']);
  node('.hp-sessions').scrollTop = 120;
  const slider = node('input[type=range]');
  slider.value = 2;
  slider.dispatchEvent(new Event('input'));
  page.dispose();
  const refreshed = [{...sessions[2], id:4, started_unix:400}, ...sessions];
  const html = page.markup(refreshed, {loaded:true});
  assert.match(html, /data-session-index="1" aria-pressed="true"/);
  node('.hp-sessions').scrollTop = 0;
  page.mount(workspace);
  assert.equal(node('.hp-sessions').scrollTop, 120);
  assert.equal(slider.value, 2);
  assert.equal(node('.hp-pin')['aria-pressed'], true);
  page.dispose();
});
