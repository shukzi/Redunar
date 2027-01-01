import {icon} from './icons.mjs';
import {refreshButtonContent} from './refresh-feedback.mjs';
import { recordingAudio } from './workspace-state.mjs';
import { replayStatusCopy } from './replay-menu-view.mjs';

const escape = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export const clipTitle = clip => clip?.file_name || 'Unnamed recording';
export function clipActionControls(favorite=false,pending=false,imported=false) {
 const action=(label,name,glyph,attributes='')=>imported&&!['compress-selected-clip','open-clip-external'].includes(name)?'':`<button type="button" class="button clip-action-button" data-action="${name}" aria-label="${label}" ${name==='favorite-selected-clip'?'':`title="${label}"`} ${attributes}>${glyph}</button>`;
 return `<div class="heading-actions clip-edit-actions" role="group" aria-label="Clip actions">${
  action('Edit filename','edit-clip-filename',icon('pencil'))+
  action(favorite?'Remove from favorites':'Add to favorites','favorite-selected-clip',icon('heart','clip-favorite-icon'),`aria-pressed="${Boolean(favorite)}" ${pending?'disabled aria-busy="true"':''}`)+
  action('Compress clip','compress-selected-clip',icon('shrink'))+
  action('Open externally','open-clip-external',icon('external-link'))+
  action('Move to trash bin','delete-selected-clip',icon('trash'))
 }</div>`;
}
export function clipFilenameStem(filename) {
  const dot=filename.lastIndexOf('.');return dot>0?filename.slice(0,dot):filename;
}
export function renamedClipFilename(filename, name) {
  const dot=filename.lastIndexOf('.');return name.trim()+(dot>0?filename.slice(dot):'');
}
export function captureSummary(runtime,{idle=false}={}) {
  const copy=replayStatusCopy(runtime);
  if(idle&&runtime?.phase==='Inactive'&&!runtime.pending_reason&&copy.statusClass==='pending'){
    copy.title='Instant Replay';
    copy.detail='Starts automatically with supported games.';
  }
  const ready=copy.statusClass==='ready';
  const recording = copy.statusClass!=='error'&&['Buffering','Saving'].includes(runtime?.phase);
  const buffer=Number(runtime?.buffered_seconds);
  const meta=ready?`${Number.isFinite(buffer)&&buffer>=0?`<span>${buffer.toFixed(0)} seconds buffered</span>`:''}${recording?`${recordingAudio(runtime)}`:''}`:'';
  return `<div class="capture-summary" data-state="${copy.statusClass}" ${copy.statusClass==='error'?'role="alert"':''}><div class="capture-status-symbol" aria-hidden="true">${icon(copy.statusClass==='error'?'warning':copy.statusClass==='ready'?'success':'pending')}</div><div class="capture-status-content"><strong class="capture-status-heading">${escape(copy.title)}</strong>${meta?`<div class="capture-status-meta">${meta}</div>`:''}${!ready&&copy.detail?`<p class="capture-status-detail">${escape(copy.detail)}</p>`:''}</div></div>`;
}
const validBytes = value => Number.isFinite(value) && value >= 0;
const bytes = value => !validBytes(value) ? '—' : value >= 1e9 ? `${(value/1e9).toFixed(1)} GB` : value >= 1e6 ? `${(value/1e6).toFixed(1)} MB` : value >= 1e3 ? `${(value/1e3).toFixed(1)} KB` : `${Math.round(value)} B`;
export function storageSummary(status) {
  const available = status?.available_bytes;
  const total = status?.total_bytes;
  const capacityKnown = validBytes(available) && validBytes(total) && total > 0 && available <= total;
  const usedPercent = capacityKnown ? 100 * (total - available) / total : null;
  const percentageLabel = capacityKnown ? usedPercent.toFixed(1).replace(/\.0$/, '') : null;
  const low = validBytes(available) && available < 5e9;
  const limit = status?.storage_limit_bytes;
  const limited = validBytes(limit) && limit < Number.MAX_SAFE_INTEGER;
  const over = limited && validBytes(status?.used_bytes) ? Math.max(0, status.used_bytes - limit) : 0;
  const budget = limited ? `${bytes(limit)} recording limit${over?` · ${bytes(over)} over limit`:''}` : '';
  const details = [capacityKnown?`${percentageLabel}% drive used · ${bytes(total)} total`:null,`Recordings ${bytes(status?.used_bytes)}`,budget].filter(Boolean).join(' · ');
  return `<section class="clip-storage${low?' low-space':''}" aria-label="Replay storage"><div class="storage-summary" role="group" aria-label="${escape(details)}">${capacityKnown?`<div class="drive-capacity" role="img" aria-label="${percentageLabel} percent of replay drive used"><i style="width:${usedPercent.toFixed(2)}%"></i></div>`:''}<strong class="storage-free">${validBytes(available)?`${bytes(available)} <small>free</small>`:'Free space unavailable'}</strong></div>${over?`<p class="storage-limit" role="status">${budget}</p>`:''}${low?'<p class="storage-warning" role="status">Low disk space. Open the clip folder to review recordings.</p>':''}</section>`;
}
export function clipFilterChips(filters) {
  const dateLabels = {'1':'Today','7':'Past week','30':'Past month'};
  return [['game',filters.game==='all'?null:filters.game],['date',filters.date==='all'?null:dateLabels[filters.date]]].filter(([,label])=>label).map(([key,label])=>`<button type="button" class="clip-filter-chip" data-remove-clip-filter="${key}" aria-label="Remove ${key} filter: ${escape(label)}">${escape(label)} ${icon('x')}</button>`).join('');
}
export function clipFiltersMarkup(clips, filters) {
  const games=[...new Set(clips.map(c=>c.game_name).filter(Boolean))].sort();
  const options=(entries,value)=>entries.map(([key,label])=>`<option value="${escape(key)}" ${value===key?'selected':''}>${escape(label)}</option>`).join('');
  const active=Number(filters.game!=='all')+Number(filters.date!=='all');
  return `<div class="clip-collection" role="group" aria-label="Clip collection"><button type="button" data-clip-scope="all" aria-pressed="${!filters.favorites}">All clips</button><button type="button" data-clip-scope="favorites" aria-pressed="${filters.favorites}">${icon('heart')} Favorites</button></div><details class="clip-filter-panel" ${active?'open':''}><summary>Filters <span data-filter-count ${active?'':'hidden'}>${active}</span><span class="filter-chevron" aria-hidden="true">${icon('chevron-down')}</span></summary><div class="clip-filter-fields"><label>Game<select aria-label="Filter clips by game" data-clip-filter="game">${options([['all','All games'],...games.map(g=>[g,g])],filters.game)}</select></label><label>Date<select aria-label="Filter clips by date" data-clip-filter="date">${options([['all','Any date'],['1','Today'],['7','Past week'],['30','Past month']],filters.date)}</select></label></div></details><div class="clip-active-filters" aria-label="Active clip filters">${clipFilterChips(filters)}</div>`;
}
export function filterClips(clips, filters, now = Date.now()) {
  const modified=c=>Number(BigInt(c.modified_unix_ns)/1000000n);
  const earliest=filters.date==='1'?new Date(new Date(now).setHours(0,0,0,0)).getTime():now-Number(filters.date)*86400000;
  return clips.filter(c=>(filters.game==='all'||c.game_name===filters.game)&&(!filters.favorites||c.favorite)&&(filters.date==='all'||modified(c)>=earliest)&&`${clipTitle(c)} ${c.file_name} ${c.game_name||''}`.toLowerCase().includes(filters.search.toLowerCase())).sort((a,b)=>filters.sort==='title'?clipTitle(a).localeCompare(clipTitle(b)):filters.sort==='oldest'?modified(a)-modified(b):modified(b)-modified(a));
}
export function comparisonSelector(sessions, selectedIndex, peerId) {
  const selected=sessions[selectedIndex];
  const peers=sessions.filter((s,index)=>index!==selectedIndex&&s.game===selected?.game);
  if(!peers.length)return '';
  return `<label class="comparison-selector">Compare with<select id="comparison-session" aria-label="Compare with session"><option value="">Choose a session</option>${peers.map(s=>`<option value="${escape(s.id)}" ${String(s.id)===peerId?'selected':''}>${escape(s.date)} · ${escape(s.time)} · ${escape(s.duration)}</option>`).join('')}</select></label>`;
}
export function microphoneSelector(devices, preferences, locked, error = null, loading = false) {
  const selected=preferences?.microphone_mode==='selected'?preferences.microphone_source:'default';
  const off=preferences?.microphone_mode==='off';
  const help='Microphone must be on, and the game must be closed, to change the input.';
  return `<div class="field microphone-device"><div><label>Microphone input</label><p id="microphone-input-help" hidden>${help}</p></div><div class="microphone-device-controls"><button class="button" type="button" data-refresh-key="inputs" title="Refresh inputs" aria-describedby="microphone-input-help" data-action="reload-microphone-devices" ${locked||off||loading?'disabled':''}>${refreshButtonContent('inputs')}</button><select aria-label="Microphone input" aria-describedby="microphone-input-help" data-microphone-source ${locked||off||loading?'disabled':''}><option value="default" ${selected==='default'?'selected':''}>System default</option>${selected!=='default'&&!devices.some(d=>d.id===selected)?`<option value="${escape(selected)}" selected>Saved input unavailable</option>`:''}${devices.map(d=>`<option value="${escape(d.id)}" ${selected===d.id?'selected':''}>${escape(d.label)}</option>`).join('')}</select></div>${loading?'<p class="small-note microphone-device-status" role="status">Loading microphone inputs…</p>':error?`<p class="small-note microphone-device-status" role="status">${escape(error)}</p>`:!devices.length?'<p class="small-note microphone-device-status">No microphone inputs found.</p>':''}</div>`;
}
