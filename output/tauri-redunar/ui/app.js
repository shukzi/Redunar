import {draftFieldChanged,launchArguments,readLaunchArguments} from './native-data.mjs';
import {libraryPicker} from './library-picker.mjs';
import {createGameProfileEditor,splitOverlay,markTabChanges} from './game-profile-editor.mjs';
import {replayPlayer} from './replay-player.mjs';
import {metricNames,effectiveMetrics,overlayMetrics,metricWidth,telemetryWidth} from './overlay-metrics.mjs';
import { trashBinMarkup, trashDeletionMarkup, trashDeletionResultMarkup } from './trash-bin.mjs';
import {icon, mountShellIcons} from './icons.mjs';
import {installToasts} from './toasts.mjs';

import {createRefreshFeedback,refreshButtonContent} from './refresh-feedback.mjs';
import { microphoneControlsMarkup, microphoneControls } from './microphone-controls.mjs';
import { playbackVolume } from './playback-volume.mjs';
import { validTrimRange, clipExportForm, bindClipExportForm, readClipExportRequest, clipExportProgressView, clipExportProgressLabel, clipExportSpinner } from './clip-export.mjs';
import { installDisclosureMotion, setDisclosureOpen } from './disclosure-motion.mjs';
import { clipPositions, animateClipArrival, mountClipThumbnail } from './clip-motion.mjs';
import './navigation-shell.mjs';
import { updateCard, updateSidebar } from './update-card.mjs';
import { dialogHeader, restartConfirmationContent, exportCompleteContent } from './dialog-view.mjs';
import { dirtyGlobalTabs, clipSortingToolbar } from './workspace-state.mjs';
import { canRetryShortcuts, installShortcutCapture } from './shortcut-state.mjs';
import { diagnosticStatus } from './diagnostic-status.mjs';
import overlayPalettes from './overlay-palettes.json';
import { mergeGameDrafts } from './game-drafts.mjs';
import { globalDraftFeedback } from './draft-feedback.mjs';
import { FPS_ONLY, overlayEdgeSpacing, panelPresets, panelPreset, selectedOverlayLayout, selectOverlayLayout } from './overlay-layout.mjs';
import { overlaySettings, updateOverlayEditor, updateOverlaySessionState } from './overlay-settings.mjs';
import { refreshWorkspacePresentation, retainControlGroups, setControlHint } from './workspace-presentation.mjs';
import { startRuntime, latestRuntimeRefresh, pollVisibleRuntime } from './runtime-polling.mjs';
import { clipPreviewLoader } from './clip-library.mjs';
import { clipVisibilityTracker } from './clip-visibility.mjs';
import { replayStatusCopy } from './replay-menu-view.mjs';
import { invoke } from '@tauri-apps/api/core';
import { getCurrentWindow } from '@tauri-apps/api/window';
import { clamp, mapGames, mapClips, mapSessions, mapDefaults, profilePayload, overridePayload, measurement, visibleSession, profileDraftChanged, shortcutDraftChanged, overrideDraftChanged } from './native-data.mjs';
import { enhancePrecisionSelects, focusPrecisionSelect, closePrecisionSelect } from './precision-selects.js';
import { updatePrecisionSliders, updatePrecisionSlider, sliderValueMarkup } from './precision-sliders.js';
import { loadGameArtwork } from './game-artwork.js';
import { gameInstallation } from './game-installation.js';
import {needsSteamSetup,nativeSteam,configured,steamLabel,showScan,steamState,manageSteam} from './steam-integration.mjs';

import { createHistoryPage } from './history-page.mjs';
import { captureSummary, storageSummary, clipActionControls, clipFiltersMarkup, clipFilterChips, filterClips, clipTitle, clipFilenameStem, renamedClipFilename, microphoneSelector } from './workspace-improvements.mjs';
const $ = (selector, root = document) => root.querySelector(selector);
installDisclosureMotion();
mountShellIcons();
const escape = value => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let listeningStorage;try{listeningStorage=window.localStorage;}catch{}
const listeningVolume=playbackVolume({storage:listeningStorage,getVideo:()=>$('#clip-video'),icon,updateSlider:updatePrecisionSlider});
const pages = [['overview','Overview'],['library','Library'],['global','Global settings'],['replay','Instant Replay'],['history','History']];
let games = [], clips = [], sessions = [];
let savedGameOverrides = new Map();

const initialDefaults = {overlay:null,preset:null,layout:null,palette:null,branding:true,position:null,edgeSpacing:null,scale:null,opacity:null,metrics:[],captureMetrics:null,replay:null,fps:null,quality:null,format:null};
const durations = [15,30,60,120,180,300,600,900];
let selectedSaveDuration = null;
let defaults = structuredClone(initialDefaults);
let draft = structuredClone(defaults);
let savedPanelPreset = 'Compact', draftPanelPreset = savedPanelPreset;
let shortcuts = Array(9).fill('');
let draftShortcuts = [...shortcuts];
let selectedGame = null, selectedClip = null;
let overviewMetric = 'fps';

let clipFilters = {search:'',game:'all',date:'all',sort:'newest',favorites:false};
let lastTrashed = [], clipTrashFeedbackTimer = null;
let microphoneDevices = [];
let microphoneInputsPending = null, microphoneInputsLoaded = false;
const pendingFavorites = new Map();
let favoriteRevision=0;
let globalTab = 'overlay', libraryTab = 'profile';
let visibleSaveBarKey = null;
let preferences = {tray:null,automaticUpdates:true,diagnosticLog:false,diagnosticLogPath:null};
let updateStatus = null, pendingUpdateAction = null;
let runningVersion=$('.build-label')?.textContent?.replace(/^Version\s+/,'')||'Current build';
let focusUpdatesOnRender=false;
let startupUpdateCheckStarted = false;
const showToast=installToasts($('#toast'));
const native = Boolean(window.__TAURI_INTERNALS__);
const appWindow = native ? getCurrentWindow() : null;
const loaded = {catalog:false,clips:false,history:false,global:false,preferences:false,replayPreferences:false};
const errors = {};
let sessionStatusKnown=false;
let hardware = null, runtime = null, modules = null, displayCapability = null, activeSession = null, replayPreferences = null, storageStatus = null, globalRevision = null, savedShortcutMap = {}, busy = false;
let observedHistoryRevision = null, lastLoadedHistoryRevision = null, historyRead = null;
const refreshFeedback=createRefreshFeedback({changed:()=>updateObservedElements()});
window.addEventListener('pagehide',()=>refreshFeedback.clear());
let observedSaveRevision = null, loadedClipRevision = null;
let lastDisplayRefresh = 0;
let shortcutStatus = {state:'Inactive',message:null,last_action:null};
let exportCancellation = null, exportGeneration = 0;
let exporting = false, exportPollTimer = null, thumbnailLoadTimer = null;
const LIVE_TIMELINE_LIMIT = 240;
let liveTimeline = {game:'',revision:null,values:[],times:[]};
let replaySavePending=false,replaySavedUntil=0,replaySavedTimer=null;
window.addEventListener('pagehide',()=>clearTimeout(replaySavedTimer));
const call = (command,args={}) => native ? invoke(command,args) : Promise.reject(new Error('Open the Redunar desktop app to use this feature.'));
const historyPage=createHistoryPage({icon,call,refreshButtonContent});
const microphonePanel=microphoneControls({call,icon,saved:preferences=>{replayPreferences=preferences;},locked:()=>!native||!replayPreferences||busy||Boolean(activeSession?.launch_locked)||Boolean(active()),enabled:()=>Boolean(replayPreferences)&&replayPreferences.microphone_mode!=='off',live:()=>Boolean(active())&&runtime?.microphone_state==='active',updateSlider:updatePrecisionSlider,errorText:error=>message(error)});
document.addEventListener('visibilitychange',()=>{if(document.hidden){void microphonePanel.suspend();void gameMicrophonePanel.suspend();}else{microphonePanel.resume();gameMicrophonePanel.resume();}});
window.addEventListener('pagehide',()=>{void microphonePanel.suspend();void gameMicrophonePanel.suspend();});

function withGameProfile(state, renderSettings) {
 const previous={draft,draftShortcuts,replayPreferences};
 draft={...draft,...state.values};draftShortcuts=[...state.shortcuts];replayPreferences=state.preferences;
 try{return renderSettings();}finally{({draft,draftShortcuts,replayPreferences}=previous);}
}
function redrawGameProfile(state) {
 withGameProfile(state,()=>updateHud());
 const count=$('#game-profile-editor .overlay-metric-count');
 if(count){const n=effectiveMetrics(state.values.preset,state.values.metrics).length;count.textContent=`${n} metric${n===1?'':'s'} enabled`;}
}
function refreshGameProfile() {
 libraryTab='profile';
 const top=scrollRoot.scrollTop,focused=document.activeElement;
 const keys=['data-game-settings-tab','data-game-field','data-game-preference','data-game-action','data-game-layout','data-game-preset','data-game-palette'];
 const key=keys.find(name=>focused?.hasAttribute(name)),value=key?focused.getAttribute(key):null;
 refreshLibraryDetail();
 scrollRoot.scrollTop=top;
 if(key)[...document.querySelectorAll(`[${key}]`)].find(control=>control.getAttribute(key)===value)?.focus({preventScroll:true});
}
const gameProfileEditor=createGameProfileEditor({
 game:()=>game(),globalValues:()=>defaults,preferences:()=>replayPreferences,shortcuts:()=>shortcuts,baselines:()=>savedGameOverrides,
 renderContent:(tab,state)=>withGameProfile(state,()=>tab==='overlay'?globalOverlay():tab==='replay'?globalReplay():globalShortcuts()),
 settingsContext,draw:redrawGameProfile,refresh:refreshGameProfile,changed:updateDirtyActionButtons,
 locked:scope=>!native||!loaded.global||busy||(scope==='replay'&&!loaded.replayPreferences)||(scope!=='overlay'&&Boolean(activeSession?.launch_locked||active())),
 session:()=>activeSession,notify,
});
const gameMicrophonePanel=microphoneControls({
 call:async(command,args={})=>{
  if(command==='set_microphone_gain'){gameProfileEditor.set('microphoneGain',args.gainDb);return gameProfileEditor.effective().preferences;}
  if(command==='start_microphone_test')return call(command,{gainDb:gameProfileEditor.effective().values.microphoneGain,enabled:gameProfileEditor.effective().values.microphone});
  return call(command,args);
 },icon,saved:()=>{},saveMessage:'Recording level changed. Save game settings to apply it.',locked:()=>!gameProfileEditor.editable('replay'),enabled:()=>gameProfileEditor.effective().values.microphone,
 live:()=>false,updateSlider:updatePrecisionSlider,errorText:error=>message(error),
});

const clipPreviews=clipPreviewLoader({call,thumbnailDataUri,updateMetadata:updateClipMetadata,updateThumbnail:updateClipThumbnail,
 current:item=>native&&clips.includes(item)&&['overview','replay'].includes(route()),
 selected:item=>clips.includes(item)&&item.id===selectedClip&&route()==='replay',
});
const visibleClips=clipVisibilityTracker({changed:scheduleClipThumbnails});
const installation = gameInstallation(call, updateObservedElements);
const message = error => error instanceof Error ? error.message : String(error);
const diagnosticDisplayStatus=()=>{const status=diagnosticStatus(preferences.diagnosticLogStatus,preferences.diagnosticLog);return status==='Logging is off.'?'':status;};
const globalProfileChanged = () => profileDraftChanged(draft,defaults);
const globalShortcutsChanged = () => shortcutDraftChanged(draftShortcuts,shortcuts);
const gameProfileChanged = value => Boolean(value)&&overrideDraftChanged(value.overrides,savedGameOverrides.get(value.id));
const emptyPanel = (title,note) => `<section class="panel empty-panel"><span class="shortcut-icon">${icon('library')}</span><h2>${escape(title)}</h2><p>${escape(note)}</p></section>`;
const active = () => activeSession && (activeSession.can_end ?? !['Idle','Ended'].includes(activeSession.phase));
const showLibraryStartGuide = () => loaded.catalog && !errors.catalog && games.length===0;
const moduleText = value => {
 if(!value)return 'Status unavailable';
 if(value==='Enabled')return 'Ready';
 if(value==='DisabledByUser')return 'Disabled';
 if(value.startsWith('UnavailableOnSystem'))return 'Unavailable';
 if(value.startsWith('PlannedUnavailable'))return 'Planned';
 return value;
};
const moduleClass = value => value==='Enabled'?'green':!value||value==='DisabledByUser'?'':'red';
const shortcutClass = value => value==='Active'?'green':value==='Starting'?'':'red';
const shortcutText = value => value==='Active'?'Active':value==='Starting'?'Starting…':value||'Inactive';
function shortcutBadge(){return `<span class="pill ${shortcutClass(shortcutStatus?.state)}" data-shortcut-status>${escape(shortcutText(shortcutStatus?.state))}</span>`;}
const workspace = $('#workspace');
const scrollRoot = $('.window-content');
const clip = () => clips.find(c=>c.id===selectedClip);
const game = () => games.find(g=>g.id===selectedGame);
const route = () => location.hash.slice(1) || 'overview';
const visiblePages = () => pages;
const time = seconds => seconds == null || !Number.isFinite(seconds) ? '—' : `${String(Math.floor(seconds/60)).padStart(2,'0')}:${String(Math.floor(seconds%60)).padStart(2,'0')}`;
const preciseTime = seconds => seconds == null || !Number.isFinite(seconds) ? '—' : `${String(Math.floor(seconds/60)).padStart(2,'0')}:${(seconds%60).toFixed(1).padStart(4,'0')}`;
const player=replayPlayer({query:$,selected:clip,call,native,applyVolume:video=>listeningVolume.apply(video),
 updateMetadata:updateClipMetadata,updateSlider:updatePrecisionSlider,setControlHint,icon,spinner:clipExportSpinner,
 time,preciseTime,exporting:()=>exporting,notify});
const {reset:resetPlayback,load:loadVideo,update:updatePlayerUi,seek:seekPlayer}=player;
window.addEventListener('pagehide',resetPlayback);

const button = (text, action, primary=false, extra='') => `<button class="button ${primary?'primary':''}" data-action="${action}" ${extra}>${text}</button>`;
function heading(title, action='') {
 return `<div class="workspace-heading"><h1>${escape(title)}</h1>${action}</div>`;
}
function stat(label,value,unit='',note='',id='') {
 return `<div class="stat"><span>${label}</span><strong${id?` id="${id}"`:""}>${value}<small>${unit}</small></strong>${note?`<p>${note}</p>`:''}</div>`;
}
function chart(values=[], unit='ms', ariaLabel='recorded frame intervals') {
 if(!values.length)return `<div class="chart empty-chart"><p>No frame times available.</p></div>`;
 const ceiling=Math.max(5,Math.ceil(Math.max(...values)/5)*5);
 const displayed=aggregateTimelinePoints(values.map((value,index)=>({x:index,value})),Math.max(1,values.length-1)).map(point=>point.value);
 const points=displayed.map((v,i)=>`${i/Math.max(1,displayed.length-1)*900},${210-v/ceiling*200}`).join(' ');
 const live=ariaLabel==='recent frame-time timeline';
 const sampleLabel=values.length===1?'reading':'readings';
 const spanLabel=live?`${values.length} ${sampleLabel} over ${time((liveTimeline.times.at(-1)-liveTimeline.times[0])/1000)}`:`${values.length} ${sampleLabel}`;
 return `<div class="chart overview-timeline-chart${live?' live-timeline-chart':''}"><div class="y-axis">${[1,.75,.5,.25].map(n=>`<span>${(ceiling*n).toFixed(1)} ${unit}</span>`).join('')}</div><svg viewBox="0 0 900 220" preserveAspectRatio="none" role="img" aria-label="${unit==='FPS'?'Frame rate':'Frame time'} over time, ${values.length} ${sampleLabel}"><defs><linearGradient id="overview-area-gradient" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f15c6c" stop-opacity=".2"/><stop offset="1" stop-color="#f15c6c" stop-opacity="0"/></linearGradient></defs>${[10,60,110,160,210].map(y=>`<path d="M0 ${y}H900" class="gridline${y===210?' gridline-baseline':''}"/>`).join('')}<polygon points="0,210 ${points} 900,210" class="overview-area"></polygon><polyline points="${points}" class="trace"/></svg></div><div class="chart-axis"><span>${live?'Older':'Reading 1'}</span><span class="chart-axis-summary">${spanLabel}</span><span>${live?'Latest sample':`Reading ${values.length}`}</span></div>`;
}

function mark(g) {return `<span class="game-mark" data-poster="${escape(g.id)}">${icon('library')}</span>`;}
function switchControl(key,label,checked,scope='global',disabled=false) {
 return `<label class="switch"><input type="checkbox" data-${scope}="${key}" aria-label="${label}" ${checked?'checked':''} ${disabled?'disabled':''}><span></span></label>`;
}
function selectControl(key,label,values,value,scope='global') {
 return `<select data-choice-switcher aria-label="${label}" data-${scope}="${key}">${values.map(v=>`<option ${String(v)===String(value)?'selected':''}>${escape(v)}</option>`).join('')}</select>`;
}
function field(label,description,control) {
 return `<div class="field"><div><label>${label}</label>${description?`<p>${description}</p>`:''}</div>${control}</div>`;
}
function ribbonWidth(preset=draft.preset||'Compact',metrics=draft.metrics) {
 return (draft.branding===false?0:94)+effectiveMetrics(preset,metrics).reduce((sum,metric)=>sum+metricWidth(metric),0);
}
function overlayPreview() {
 const preset=draft.preset||'Compact';
 const layout=draft.layout||'Telemetry';
 const palette=overlayPalettes[draft.palette]||overlayPalettes.Redunar;
 return `<div class="overlay-scene vulkan-reference"><div id="hud" class="hud" data-position="${draft.position}" data-preset="${escape(preset)}" data-layout="${escape(layout)}" style="--hud-scale:${draft.scale/100};--hud-preview-fit:1;--hud-telemetry-width:${telemetryWidth(effectiveMetrics(draft.preset,draft.metrics))}px;--hud-ribbon-width:${ribbonWidth(preset,draft.metrics)}px;--hud-opacity:${draft.opacity/100};--hud-accent:${palette[0]};--hud-panel:${palette[1]};--hud-text:${palette[2]};--hud-muted:${palette[3]};--hud-border:${palette[4]}">${hudContent()}</div></div>`;
}
function hudContent() {
 const preset=draft.preset||'Compact';
 if(preset==='FPS only')return `<div class="hud-fps-only"><span>FPS</span><b>144</b></div>`;
 const shown=effectiveMetrics(preset,draft.metrics);
 const items=overlayMetrics.filter(([name])=>shown.includes(name));
 if(draft.layout==='Ribbon')return `${draft.branding===false?'':'<div class="hud-layout-brand"><span>REDUNAR</span></div>'}${items.map(([name,label,value])=>`<div class="hud-ribbon-metric" style="width:${metricWidth(name)}px"><small>${label}</small><b>${value}</b></div>`).join('')}`;
 const header=draft.branding===false?'':'<div class="hud-telemetry-head"><span>REDUNAR</span><small>FRAME METRICS</small></div>';
 return `${header}${items.map(([,label,value])=>`<div class="hud-telemetry-row"><span>${label}</span><b>${value}</b></div>`).join('')}`;
}
function replaySaveActions() {
 return `<div class="heading-actions replay-save-actions"><label class="replay-duration-label">Save last <select id="save-duration" aria-label="Replay duration">${durations.map(d=>`<option value="${d}" ${d===(selectedSaveDuration??Number(replayPreferences?.initial_save_duration_seconds||30))?'selected':''}>${d<60?d+' seconds':d/60+(d===60?' minute':' minutes')}</option>`).join('')}</select></label>${button(`${icon('plus')} <span class="replay-save-label"><span data-replay-save-label aria-live="polite">Save replay</span></span> <span class="replay-shortcut-slot" hidden><kbd id="save-replay-shortcut" aria-hidden="true" hidden></kbd></span>`,'save-replay',true,`aria-label="Save replay" ${!runtime?.can_save?'disabled':''}`)}</div>`;
}
function replayCaptureBar(page) {
 return `<div class="replay-capture-bar ${page==='overview'?'overview-capture-bar':''}"><div id="session-capture-summary">${captureSummary(runtime)}</div>${replaySaveActions()}</div>`;
}
function replay() {
 const c=clip();
 const usedBytes=storageStatus?.used_bytes??clips.reduce((sum,item)=>sum+item.bytes,0);

 return `<div class="workspace-heading replay-page-heading"><h1>Instant Replay</h1><a class="button replay-settings-link" href="#global" data-global-tab="replay">${icon('global')} Capture settings</a></div>`+`
 ${replayCaptureBar('replay')}<div class="replay-workspace"><section class="editor${c?'':' replay-empty-editor'}"><div id="replay-selection">${replaySelection(c)}</div>
</section><aside class="clip-browser"><div class="section-heading"><h3>Saved clips</h3><div class="heading-actions clip-library-actions">${button(icon('folder-open'),'folder',false,'aria-label="Clip folder" title="Clip folder"')}${button(refreshButtonContent('clips'),'reload-clips',false,'data-refresh-key="clips" aria-label="Refresh clips" title="Refresh clips"')}${button(icon('trash'),'view-clip-trash',false,'aria-label="Trash bin" title="Trash bin"')}</div></div><label class="search">${icon('search')}<input type="search" id="clip-search" placeholder="Find a clip" aria-label="Find a clip" value="${escape(clipFilters.search)}"></label>${clipFiltersMarkup(clips,clipFilters)}<div id="clip-organizing-controls">${clipSortingControlsMarkup()}</div><div class="clip-trash-feedback" id="clip-trash-feedback" ${lastTrashed.length?'':'hidden'}><span>${lastTrashed.length} ${lastTrashed.length===1?'clip':'clips'} moved to trash bin</span><button class="text-button" data-action="undo-clip-trash">Undo</button></div><div class="clip-list">${clipRows()}</div>${storageSummary({...storageStatus,used_bytes:usedBytes})}</aside></div>`;
}

function replaySelection(c) {
 if(!c){
  const failed=Boolean(errors.clips),loading=!loaded.clips&&!failed;
  const title=failed?'Clips unavailable':loading?'Loading clips…':'No saved clips yet';
  const note=errors.clips||(loading?'':'Save a replay to watch and trim it here.');
  return `<div class="replay-empty-state"><span class="replay-empty-icon">${loading?clipExportSpinner():icon(failed?'warning':'replay')}</span><div class="replay-empty-copy"><h2>${title}</h2>${note?`<p>${escape(note)}</p>`:''}</div>${failed?button('Try again','reload-clips'):''}</div>`;
 }
 return `<div class="clip-title-tools"><div class="clip-name"><strong data-selected-clip-title>${escape(clipTitle(c))}</strong><small>${escape(c.date)} · ${escape(c.size)} · ${escape(c.file_name.split('.').pop().toUpperCase())}</small></div>${clipActionControls(Boolean(c.favorite),pendingFavorites.has(c.id),c.imported)}</div><div class="player native-player"><div class="native-video-stage"><video id="clip-video" ${c.thumbnail?`poster="${c.thumbnail}"`:""} preload="auto" aria-label="${escape(clipTitle(c))}"></video><div class="native-video-specs" id="clip-video-specs"></div><button class="center-play" id="center-play" data-player="toggle" aria-label="Play clip" hidden>${icon('play')}</button><div class="media-state-overlay" id="media-state-overlay" role="status"><div><strong id="media-state-title">Preparing the clip…</strong><p id="media-state-detail">Getting your local capture ready for playback.</p><div class="heading-actions"><button class="button" id="retry-clip" data-action="retry-clip" hidden>Retry playback</button>${button('Open externally','open-clip-external')}</div></div></div><div class="native-video-caption"><strong>${escape(c.imported?'Imported clip':c.game_name||'Game unknown')}</strong></div></div>
 <div class="player-controls"><button id="clip-play-toggle" class="icon-button player-toggle" type="button" data-player="toggle" aria-label="Play clip" data-tooltip-needed="true">${icon('play')}</button><button class="icon-button transport-jump" type="button" data-player="back" aria-label="Back five seconds">−5</button><button class="icon-button transport-jump" type="button" data-player="forward" aria-label="Forward five seconds">+5</button><input id="player-seek" type="range" min="0" max="0" value="0" step="0.05" aria-label="Seek in selected clip" aria-hidden="true" tabindex="-1" disabled>${listeningVolume.markup()}<span class="timecode" id="clip-time">00:00 / 00:00</span></div>
 </div>
 <section class="replay-clip-editor clip-trim-strip" aria-label="Playback and trim controls">
 <div class="clip-time-ruler" id="clip-time-ruler" aria-hidden="true">${Array(7).fill('<span>—</span>').join('')}</div>
 <div class="clip-timeline" id="clip-timeline" data-timeline="seek" role="slider" tabindex="0" aria-label="Playback and trim position" aria-disabled="true" aria-valuemin="0" aria-valuemax="1" aria-valuenow="0"><canvas class="clip-filmstrip" id="clip-filmstrip" aria-hidden="true"></canvas><div class="clip-filmstrip-shade"></div><div class="timeline-selection" id="trim-selection"></div><button class="timeline-handle start" id="trim-start-bar" data-timeline="start" role="slider" aria-label="Trim start" aria-valuemin="0" aria-valuemax="1" aria-valuenow="0" disabled></button><span class="timeline-playhead" id="clip-playhead" aria-hidden="true"></span><button class="timeline-handle end" id="trim-end-bar" data-timeline="end" role="slider" aria-label="Trim end" aria-valuemin="0" aria-valuemax="1" aria-valuenow="1" disabled></button></div>
 <div class="clip-editor-footer"><span class="trim-time">In <output id="trim-start-value">—</output></span><span class="trim-time">Out <output id="trim-end-value">—</output></span><span class="trim-time selection-time">Selected <output id="clip-selected-duration">—</output></span><button class="text-button" data-action="reset-trim" disabled>Reset</button>${button(`${icon('download')} Export`,'export',false,'id="export-clip-button" hidden disabled')}</div><p class="clip-preview-status" id="clip-preview-status" role="status" aria-live="polite" hidden>Loading frame previews…</p></section>`;
}

function clipRows(filter=clipFilters.search) {
 clipFilters.search=filter;
 const filtered=filterClips(clips,clipFilters);
 const warning=errors.clips?`<p class="small-note" role="status">Could not refresh clips. ${clips.length?'Showing the last known list. ':''}${escape(errors.clips)}</p>`:'';
 return warning+(filtered.map(c=>`<div class="clip-card ${selectedClip===c.id?'selected':''}"><button type="button" class="clip-star" ${c.imported?'hidden disabled':''} data-favorite-clip="${escape(c.id)}" aria-label="${c.favorite?'Remove from':'Add to'} favorites: ${escape(clipTitle(c))}" aria-pressed="${Boolean(c.favorite)}" ${pendingFavorites.has(c.id)?'disabled aria-busy="true"':''}>${icon('heart','clip-favorite-icon')}</button><button class="clip-select" data-clip="${escape(c.id)}" aria-pressed="${selectedClip===c.id}"><span class="thumbnail native-thumbnail">${c.thumbnail?`<img src="${c.thumbnail}" alt="">`:icon('play')}<span data-clip-duration>${time(c.duration)}</span></span><strong class="clip-title">${escape(clipTitle(c))}</strong><span class="clip-game">${escape(c.game_name||'Game unknown')}</span><small>${escape(c.date)}<span>${escape(c.size)}</span></small></button></div>`).join('')||`<div class="clip-empty"><strong>${clips.length?'No matching clips':'No saved clips yet'}</strong>${clips.length?button('Clear filters','clear-clip-filters'):'<p>Save recent gameplay during a supported session. Captures stay on this device.</p>'}</div>`);
}
function updateClipBrowserControls(){
 const count=filterClips(clips,clipFilters).length;
 const results=$('#clip-result-count');if(results)results.textContent=`${count} ${count===1?'clip':'clips'}`;
 document.querySelectorAll('[data-clip-scope]').forEach(button=>button.setAttribute('aria-pressed',String((button.dataset.clipScope==='favorites')===clipFilters.favorites)));
 const badge=$('[data-filter-count]');if(badge){const active=Number(clipFilters.game!=='all')+Number(clipFilters.date!=='all');badge.textContent=String(active);badge.hidden=active===0;}
 const chips=$('.clip-active-filters');if(chips)chips.innerHTML=clipFilterChips(clipFilters);
}
function clipSortingControlsMarkup() {
 return clipSortingToolbar(filterClips(clips,clipFilters).length,clipFilters.sort);
}
function refreshClipSortingControls() {
 const controls=$('#clip-organizing-controls');
 if(controls){
  const sort=$('[data-clip-filter="sort"]',controls);
  if(sort)sort.value=clipFilters.sort;else controls.innerHTML=clipSortingControlsMarkup();
  enhancePrecisionSelects(controls);
 }
}
function refreshClipTrashFeedback(){
 const feedback=$('#clip-trash-feedback');
 if(feedback){feedback.hidden=!lastTrashed.length;feedback.querySelector('span').textContent=`${lastTrashed.length} ${lastTrashed.length===1?'clip':'clips'} moved to trash bin`;}
}
function clearClipTrashFeedback(){clearTimeout(clipTrashFeedbackTimer);clipTrashFeedbackTimer=null;lastTrashed=[];refreshClipTrashFeedback();}
function showClipTrashFeedback(fileNames){
 clearTimeout(clipTrashFeedbackTimer);lastTrashed=fileNames;
 // Only the Undo notice expires; recordings remain recoverable in the trash bin.
 clipTrashFeedbackTimer=setTimeout(()=>{lastTrashed=[];clipTrashFeedbackTimer=null;refreshClipTrashFeedback();},10000);
}
function refreshClipRail(newIds=new Set()){
 refreshClipSortingControls();refreshClipTrashFeedback();
 const rail=$('.clip-list');if(rail){
  const top=rail.scrollTop,focused=document.activeElement;
  const clipId=focused?.dataset.clip||focused?.dataset.favoriteClip;
  const focusKey=focused?.dataset.clip?'clip':'favoriteClip';
  const positions=newIds.size?clipPositions(rail):new Map();
  rail.innerHTML=clipRows();
  if(clipId)Array.from(rail.querySelectorAll('[data-clip],[data-favorite-clip]')).find(el=>el.dataset[focusKey]===clipId)?.focus({preventScroll:true});
  rail.scrollTop=top;
  visibleClips.bind(rail);
  animateClipArrival(rail,positions,newIds);
  updateClipBrowserControls();scheduleClipThumbnails();
 }
}
function presentClipInventory(){
 // Other pages only display the sidebar count. Rebuilding Library/Settings for
 // an unrelated clip arrival restarts their native checks and drops focus.
 if(!['overview','replay'].includes(route())){
  const count=$('#navigation .nav-count'),text=String(clips.length);
  if(count&&count.textContent!==text)count.textContent=text;
  arrivingClipIds.clear();return;
 }
 // Refresh the browser even while a clip plays or prepares. Rebuilding the
 // whole workspace would cancel playback, trim state and pending seeks.
 if(route()!=='replay'||!$('#clip-video')||$('#clip-video').dataset.clipId!==selectedClip||$('#clip-video').dataset.clipIdentity!==(clip()?.identity||'')){
  const collection=$('.recent-capture-grid')||$('.clip-list'),positions=collection&&arrivingClipIds.size?clipPositions(collection):new Map(),newIds=arrivingClipIds;
  arrivingClipIds=new Set();render();
  const refreshed=$('.recent-capture-grid')||$('.clip-list');if(refreshed)animateClipArrival(refreshed,positions,newIds);
  return;
 }
 const visibleIds=new Set(Array.from(document.querySelectorAll('[data-clip]'),button=>button.dataset.clip));
 const newIds=new Set(clips.filter(item=>!visibleIds.has(item.id)&&arrivingClipIds.has(item.id)).map(item=>item.id));
 arrivingClipIds.clear();
 refreshClipRail(newIds);
 const gameFilter=$('[data-clip-filter="game"]');
 if(gameFilter){
  const names=[...new Set(clips.map(c=>c.game_name).filter(Boolean))].sort();
  if(clipFilters.game!=='all'&&!names.includes(clipFilters.game))names.push(clipFilters.game);
  gameFilter.innerHTML=`<option value="all">All games</option>`+names.map(name=>`<option value="${escape(name)}">${escape(name)}</option>`).join('');
  gameFilter.value=clipFilters.game;enhancePrecisionSelects(gameFilter.parentElement);
 }
 refreshClipStorage();
 const count=$('.nav-link[href="#replay"] .nav-count');if(count)count.textContent=String(clips.length);
}
function refreshClipStorage(){
 const storage=$('.clip-storage');
 if(storage)storage.outerHTML=storageSummary({...storageStatus,used_bytes:storageStatus?.used_bytes??clips.reduce((sum,item)=>sum+item.bytes,0)});
}
function syncClipFilterFields(){document.querySelectorAll('[data-clip-filter]').forEach(field=>{field.value=clipFilters[field.dataset.clipFilter];});enhancePrecisionSelects(workspace);}

async function saveClipDetails(item,changes,source){
 if(pendingFavorites.has(item.id)||busy)return;
 const key=item.id,sourceIsRail=Boolean(source?.dataset.favoriteClip),restoreFocus=source===document.activeElement;
 favoriteRevision++;
 const request=call('set_clip_details',{fileName:item.file_name,...changes});
 pendingFavorites.set(key,request);
 const controls=()=>Array.from(document.querySelectorAll('[data-favorite-clip],[data-action="favorite-selected-clip"]')).filter(button=>button.dataset.favoriteClip===key||(!button.dataset.favoriteClip&&selectedClip===key));
 const syncPending=()=>controls().forEach(button=>{button.disabled=pendingFavorites.has(key)||busy;if(pendingFavorites.has(key))button.setAttribute('aria-busy','true');else button.removeAttribute('aria-busy');});
 syncPending();
 try {
  const result=await request;
  Object.assign(item,result);
  // The Favorites filter still needs a list refresh when a clip enters/leaves it.
  if(clipFilters.favorites)refreshClipRail();else updateClipBrowserControls();
  for(const button of controls()){
   button.setAttribute('aria-pressed',String(Boolean(item.favorite)));
   button.setAttribute('aria-label',button.dataset.favoriteClip?`${item.favorite?'Remove from':'Add to'} favorites: ${clipTitle(item)}`:item.favorite?'Remove from favorites':'Add to favorites');
  }
  const title=$('[data-selected-clip-title]');if(title&&selectedClip===item.id)title.textContent=clipTitle(item);
  const video=$('#clip-video');if(video&&selectedClip===item.id)video.setAttribute('aria-label',clipTitle(item));
 } finally {
  pendingFavorites.delete(key);syncPending();
  const feedback=controls().find(button=>Boolean(button.dataset.favoriteClip)===sourceIsRail);
  if(feedback&&restoreFocus&&(document.activeElement===source||document.activeElement===document.body))feedback.focus({preventScroll:true});
 }
}

// These labels describe saved feature choices, not current capture readiness.
function sessionFeaturesLabel(summary) {
 const labels={'Metrics enabled':'Metrics on','Metrics disabled':'Metrics off','replay enabled':'Replay on','replay disabled':'Replay off'};
 return summary?.split(' · ').map(label=>labels[label]||label).join(' · ')||'No session running';
}
function overview() {
 const meter=(name)=>`<div class="hardware"><div class="hardware-heading"><span>${name}</span><strong><b id="${name}-load">—</b><small>%</small></strong></div><div class="meter"><i id="${name}-meter"></i></div><p id="${name}-model">Loading hardware details…</p><div class="temperature-heading"><span>Temperature</span><b id="${name}-temp">—</b></div><div class="meter temperature-meter" role="img" aria-label="${name} temperature scale from 0 to 100 degrees Celsius"><i id="${name}-temperature-meter"></i></div></div>`;
 return heading('Overview')+`
 <section class="session-banner status-footer"><div class="session-main"><div class="session-game"><span class="game-mark">${icon('play')}</span><div><small id="session-phase">Loading session…</small><h2 id="session-name"></h2><p id="session-idle-help" hidden>Launch a game from your library to start a session.</p></div></div><div class="session-end"><div class="session-time"><small>Time played</small><time id="session-timer" aria-label="Session elapsed time">—</time></div>${button('End session','end-session',true,active()?'':'hidden')}</div></div><div class="session-footer"><span id="session-profile">Settings unavailable</span><span id="session-captures">Clip count unavailable</span><span id="session-features">Loading session status…</span></div></section>
 <div class="session-feedback"><p id="session-note" role="status"></p></div>${replayCaptureBar('overview')}
 <div id="library-start-guide" class="library-start-guide" ${showLibraryStartGuide()?'':'hidden'}><div><strong>Add your first game</strong><p>Open Library to find installed games or add a game.</p></div><a class="button" href="#library">Open Library</a></div>
 <div class="overview-grid"><section class="panel pacing-panel"><div class="section-heading"><div class="frame-pacing-heading"><h2>Frame pacing</h2></div><div class="history-view-toggle overview-view-toggle">${[['fps','FPS'],['frame','Frame time']].map(([id,label])=>`<button data-overview-view="${id}" class="${overviewMetric===id?'active':''}" aria-pressed="${overviewMetric===id}">${label}</button>`).join('')}</div></div><div class="telemetry-row">${stat('Average frame rate','—','FPS','','live-fps')}${stat('1% low','—','FPS','','live-low')}${stat('0.1% low','—','FPS','','live-lowest')}${stat('Average frame time','—','ms','','live-frame-time')}</div><div id="live-chart">${chart()}</div><div class="panel-footer"><span><i class="legend"></i><span id="overview-chart-label">Frame rate</span></span><a href="#history">Open History ${icon('arrow')}</a></div></section>
 <section class="panel system-panel"><h2>System metrics</h2><p>Current usage and temperatures</p>${meter('GPU')}${meter('CPU')}${['ram','vram'].map(name=>`<div class="memory-block"><div><span>${name.toUpperCase()}</span><b id="${name}-used">—</b></div><div class="meter"><i id="${name}-meter"></i></div><p id="${name}-total">Total memory unavailable</p><p id="${name}-available"></p></div>`).join('')}<p class="temperature-scale">Temperature bars: 0–100°C</p></section></div>
 <section class="recent-captures"><div class="section-heading"><div><h2>Recent captures</h2><p id="overview-replay-status">Loading replay status…</p></div><a href="#replay">View all clips ${icon('arrow')}</a></div><div class="recent-capture-grid">${clips.slice(0,3).map(c=>`<a href="#replay" data-recent-clip="${escape(c.id)}"><span class="recent-thumbnail">${c.thumbnail?`<img src="${c.thumbnail}" alt="">`:icon('play')}<span data-clip-duration>${time(c.duration)}</span></span><span><strong>${escape(c.game_name||'Game unknown')}</strong><small class="recent-clip-file" title="${escape(c.file_name)}">${escape(c.file_name)}</small><small>${escape(c.date)} · ${escape(c.size)}</small></span></a>`).join('')||'<p class="empty">Saved clips appear here.</p>'}</div></section>`;
}

const picker=libraryPicker({
 game,games:()=>games,dirty:gameProfileChanged,escape,mark,pinButton,
 select:id=>{
  if(id!==selectedGame){selectedGame=id;render();}
  const active=$('.favorites [data-pinned-game][aria-pressed=true]');
  active?.closest('.favorite').scrollIntoView({block:'nearest',inline:'nearest'});
 },
 artwork:()=>loadGameArtwork(workspace,call),
});
function orphanedChanges(state){
 const known=new Set(games.filter(nativeSteam).map(g=>g.steam_app_id));
 return state.pending.filter(c=>!known.has(c.app));
}
let reminderRequest=0;
async function refreshSteamReminder(){
 const request=++reminderRequest,g=game(),note=$('.game-title small');
 const recovery=$('[data-action=review-queued]');
 if(!recovery)return;
 const state=await steamState(call);
 if(request!==reminderRequest||!recovery.isConnected)return;
 recovery.hidden=!orphanedChanges(state).length;
 if(!g||!note||!nativeSteam(g)||game()?.id!==g.id)return;
 const ready=configured(g,state);
 const pending=state.pending?.find(change=>change.game===g.id||change.app===g.steam_app_id);
 for(const el of document.querySelectorAll('.game-cover-actions [data-action=manage-steam]')){
  el.textContent=steamLabel(g,state);
  el.hidden=Boolean(el.closest('.game-more'))!==Boolean(ready||pending);
 }
 note.textContent=pending?(pending.enable?'Steam setup pending':'Steam removal pending'):ready?'Steam integration configured':g.launcher;
}
const pinsKey='redunar.library.pins';
function readPins(){
 try{
  const ids=JSON.parse(localStorage.getItem(pinsKey));
  if(Array.isArray(ids))return [...new Set(ids.filter(id=>typeof id==='string'))];
 }catch{ /* Storage can be unavailable in a restricted webview. */ }
 return [];
}
let pins=readPins();
function pinButton(g){
 const active=pins.includes(g.id);
 const label=(active?'Unpin ':'Pin ')+escape(g.name);
 return `<button type="button" class="pin-game" data-pin="${escape(g.id)}" aria-label="${label}" title="${label}" aria-pressed="${active}">${icon('star')}</button>`;
}
function savePins(){
 try{localStorage.setItem(pinsKey,JSON.stringify(pins))}catch{notify('Favorites will only last until you reload this page.')}
}
function favoriteRows(){
 const lookup=new Map(games.map(g=>[g.id,g]));
 return pins.map(id=>lookup.get(id)).filter(Boolean).map(g=>`<div class="favorite"><button data-pinned-game="${escape(g.id)}" class="${gameProfileChanged(g)?'has-draft':''}" aria-pressed="${g.id===game().id}">${mark(g)}<span><strong>${escape(g.name)}</strong><small>${gameProfileChanged(g)?'Unsaved changes':escape(g.launcher)}</small></span></button>${pinButton(g)}</div>`).join('')||'<span class="pin-tip">Star games to pin them here.</span>';
}
document.addEventListener('click',event=>{
 const pin=event.target.closest('[data-pin]');
 if(!pin)return;
 const id=pin.dataset.pin,active=pins.includes(id);
 const item=games.find(g=>g.id===id);
 if(!item)return;
 const rail=$('.favorites'),index=Array.from(rail?.querySelectorAll('[data-pin]')||[]).indexOf(pin);
 pins=active?pins.filter(x=>x!==id):[...pins,id];
 savePins();
 for(const b of document.querySelectorAll('[data-pin]')){
  if(b.dataset.pin!==id)continue;
  b.setAttribute('aria-pressed',String(!active));
  b.title=(active?'Pin ':'Unpin ')+item.name;
  b.setAttribute('aria-label',b.title);
 }
 if(rail){
  rail.innerHTML=favoriteRows();loadGameArtwork(rail,call);
  if(!active)rail.scrollLeft=rail.scrollWidth;
  if(index>=0){
   const others=rail.querySelectorAll('[data-pin]');
   (others[index]||others[index-1]||$('#choose-game')).focus();
  }
 }
},true);
const libraryMenus='.game-more,.library-more';
function closeOtherMenus(target){
 for(const menu of document.querySelectorAll(':is('+libraryMenus+')[open]')){
  if(!menu.contains(target))setDisclosureOpen(menu,false);
 }
}
document.addEventListener('focusin',event=>closeOtherMenus(event.target));
document.addEventListener('keydown',event=>{
 const more=event.target.closest(libraryMenus);
 if(!more||!['ArrowDown','ArrowUp','Home','End'].includes(event.key))return;
 event.preventDefault();
 setDisclosureOpen(more,true);
 const options=[...more.querySelectorAll('button:not([hidden]):enabled')];
 const i=options.indexOf(event.target);
 const index=event.key==='Home'?0:event.key==='End'?options.length-1:event.key==='ArrowDown'?(i+1)%options.length:i<=0?options.length-1:i-1;
 options[index]?.focus();
});
function browseGames(){
return `<div class="library-switcher" aria-label="Games">${picker.markup(game())}<div class="pinned-list favorites" role="group" aria-label="Pinned games">${favoriteRows()}</div></div>`;
}
document.addEventListener('click',event=>{
 const item=event.target.closest('[data-pinned-game]');
 if(!item)return;
 selectedGame=item.dataset.pinnedGame;
 render();
 $('.library-switcher [data-pinned-game][aria-pressed=true]')?.focus({preventScroll:true});
});
function library() {
 const g=game();
 const recovery=button('Pending Steam changes','review-queued',false,'hidden');
 const header=heading('Library',`${g?browseGames():''}<div class="library-tools">${recovery}${button(refreshButtonContent('catalog'),'reload-games',false,'data-refresh-key="catalog" title="Refresh library" aria-label="Refresh library"')}<div class="scan-split">${button(icon('plus')+' Scan installed games','scan-games')}<details class="library-more"><summary class="button" aria-label="More ways to add games">${icon('chevron-down')}</summary><div>${button('Add game manually','add-game')}</div></details></div></div>`);
 const retry=button('Retry','reload-games');
 if(!g)return heading('Library',recovery+(errors.catalog?'':button(refreshButtonContent('catalog'),'reload-games',false,'data-refresh-key="catalog" title="Refresh library" aria-label="Refresh library"')))+`<section class="panel empty-panel"><span class="shortcut-icon">${icon('library')}</span><h2>${errors.catalog?'Library unavailable':'No games yet'}</h2><p>${escape(errors.catalog||'Scan for installed games or add a game yourself.')}</p><div class="heading-actions">${errors.catalog?retry:button('Scan installed games','scan-games',true)+button('Add manually','add-game')}</div></section>`;
 return header+(errors.catalog?`<div class="info-note" role="alert">Library could not refresh. Your edits are kept. ${escape(errors.catalog)} ${retry}</div>`:'')+
 `<div class="library-workspace with-games"><section class="game-detail library-editor"><div class="game-cover ${g.color}"><div class="game-cover-banner" data-banner="${escape(g.id)}"></div><div class="game-title"><div class="pin-heading"><h2 tabindex="-1">${escape(g.name)}</h2>${pinButton(g)}</div><small>${escape(g.launcher)}</small></div><div class="game-cover-actions"><div class="game-launch-action">${button(`${icon('play')} Launch game`,'launch-game',true,'disabled aria-describedby="game-installation-note"')}<small id="game-installation-note" aria-live="polite"></small></div>${nativeSteam(g)?button('Set up Steam','manage-steam',false,'hidden'):''}${button(icon('settings')+' Launch settings','edit-launch')}<details class="game-more"><summary class="button" aria-label="More game actions">More ${icon('chevron-down')}</summary><div>${nativeSteam(g)?button('Remove Steam integration','manage-steam',false,'hidden'):''}${button('Reset to Global settings','reset-game')}${button('Remove from library','remove-game')}</div></details></div></div>${libraryTabContent(g)}</section></div>${gameSaveBar(g)}`;
}
function libraryTabContent(g) {
 return gameProfileEditor.markup(g,detectionDetails(g));
}
function detectionDetails(g) {
 return libraryTab==='match'?`<div class="game-detection">${g.steam_app_id?field('Steam App ID','Identifies the game in Steam.',`<code>${escape(g.steam_app_id)}</code>`):field('Program file','The file that Redunar matches to this game.',`<code class="launch-match-value">${escape(g.exe)}</code>`)}${g.steam_app_id?field('Steam program','The file Redunar uses to start Steam.',`<code>${escape(g.exe)}</code>`):''}${field('Launcher','',`<span>${escape(g.launcher)}</span>`)}</div>`:null;
}
function showLibraryTab(tab) {
 if(libraryTab===tab||!['profile','match'].includes(tab))return;
 libraryTab=tab;refreshLibraryDetail();document.querySelector(".profile-tabs [aria-selected=true]")?.focus({preventScroll:true});
}
function refreshLibraryDetail() {
 const body=$('.game-detail > .detail-body'),g=game();
 if(!body||!g)return;
 closePrecisionSelect();
 // Keep focus, hover and the moving underline on the same tab nodes.
 const activeTab=libraryTab==='match'?'match':gameProfileEditor.selectedTab();
 body.querySelector('.profile-shared-controls').innerHTML=gameProfileEditor.panel(g,detectionDetails(g));
 for(const button of body.querySelectorAll('.profile-tabs > button')){
  const selected=(button.dataset.gameSettingsTab||button.dataset.libraryTab)===activeTab;
  button.classList.toggle('active',selected);button.setAttribute('aria-selected',String(selected));
 }
 updateDirtyActionButtons();
 gameMicrophonePanel.mount($('.game-detail'));
 if(libraryTab==='profile')gameProfileEditor.redraw();
 enhancePrecisionSelects($('.game-detail'));updateObservedElements();refreshWorkspacePresentation();
 if(!native||!loaded.catalog)$('.game-detail > .detail-body').querySelectorAll('button,input,select').forEach(el=>el.disabled=true);
}
function gameSaveBar(g) {
 return `<div class="game-save-bar change-save-bar" ${gameProfileChanged(g)?'':'hidden'}><span id="game-save-state">${gameProfileChanged(g)?'Unsaved changes':'All changes saved'}</span><div class="heading-actions">${button('Discard changes','discard-game',false,gameProfileChanged(g)?'':'disabled')}${button('Save changes','save-game',true,gameProfileChanged(g)?'':'disabled')}</div></div>`;
}
function globalSettings() {
 if(!loaded.global)return heading('Global settings',button('Reload defaults','reload-global'))+emptyPanel('Saved defaults unavailable',errors.global||'Connecting to Redunar…');
 const emptyCustom=globalTab!=='shortcuts'&&draft.preset==='Custom'&&!draft.metrics.length;
 const profileChanged=globalProfileChanged(),shortcutsChanged=globalShortcutsChanged();
 const anyChanged=profileChanged||shortcutsChanged;
 const currentChanged=globalTab==='shortcuts'?shortcutsChanged:profileChanged;
 const saveBar=`<div class="settings-save-bar change-save-bar" ${anyChanged?'':'hidden'}><span id="global-save-feedback" role="status"></span><div class="heading-actions">${button('Discard changes','discard-global',false,anyChanged?'':'disabled')}${button(globalTab==='shortcuts'?'Save shortcut assignments':'Save changes','save-global',true,(!currentChanged||emptyCustom)?'disabled':'')}</div></div>`;
 return heading('Global settings',defaultsConflict?button('Reload defaults','merge-defaults'):'')+
 `<div class="tabbar global-tabs">${[['overlay','Overlay'],['metrics','Metrics'],['replay','Instant Replay'],['shortcuts','Shortcuts']].map(([id,label])=>`<button data-global-tab="${id}" class="${globalTab===id?'active':''}" aria-pressed="${globalTab===id}">${label}</button>`).join('')}</div>${globalTab==='overlay'||globalTab==='metrics'?overlayPage():settingsContext(globalTab,globalTab==='replay'?globalReplay():globalShortcuts())}${saveBar}`;
}
function overlayPage(){
 const template=document.createElement('template');
 template.innerHTML=globalOverlay();
 splitOverlay(template,globalTab);
 return template.innerHTML;
}
function settingsContext(tab,content){
 if(!['shortcuts','match'].includes(tab))return content;
 return `<div class="context-grid"><div>${content}</div><aside class="context-panel" data-context="${tab}"></aside></div>`;
}
function refreshContext(){
 const panel=$('[data-context]');if(!panel)return;
 const local=route()==='library',profile=local?gameProfileEditor.effective():null;
 let title,rows,hint;
 if(panel.dataset.context==='shortcuts'){
  title='Assigned shortcuts';
  const keys=profile?.shortcuts||draftShortcuts;
  const normalized=keys.map(k=>(k||'').replaceAll(' ','').toLowerCase());
  const duplicates=normalized.filter((k,i)=>k&&normalized.indexOf(k)!==i);
  rows=keys.flatMap((k,i)=>k?[[i?'Save '+durations[i-1]+' s':'Replay menu',k]]:[]);
  hint=duplicates.length?'Resolve duplicate shortcuts before saving.':rows.length?'Press Delete to clear a shortcut.':'No shortcuts assigned.';
 }else{
  const g=game();title='Game details';rows=[['Launcher',g.launcher],['Game',g.name]];
  hint=g.steam_app_id?'Steam identifies this game by its App ID.':'Redunar matches the program file when the game starts.';
 }
 const markup=`<h2>${title}</h2><dl>${rows.map(([k,v])=>`<dt>${escape(k)}</dt><dd>${escape(v||'Unavailable')}</dd>`).join('')}</dl><p>${hint}</p>`;
 if(panel.dataset.content!==markup){panel.innerHTML=markup;panel.dataset.content=markup;}
}
function globalOverlay() {
 const swatches=Object.entries(overlayPalettes).map(([name,colors])=>`<button type="button" class="overlay-palette" data-palette="${name}" aria-label="${name} palette" aria-pressed="${draft.palette===name}" style="--swatch:${colors[0]}"></button>`).join('');
 const recording=switchControl('captureMetrics','Record session metrics',draft.captureMetrics);
 const visibility=switchControl('overlay','Show overlay',draft.overlay);
 const sliders=[
  ['edgeSpacing','Edge spacing',0,overlayEdgeSpacing.maxPixels,overlayEdgeSpacing.stepPixels,'px',overlayEdgeSpacing.defaultPixels],
  ['scale','Scale',50,200,5,'%',100],
  ['opacity','Opacity',0,100,1,'%',50],
 ];
 const ranges=sliders.map(([key,label,min,max,step,unit,defaultValue])=>{
  const defaultLabel=`<span hidden id="${key}-default">Default: ${defaultValue}${unit==='px'?' ':''}${unit}</span>`;
  const defaultPosition=(defaultValue-min)/(max-min);
  return field(label,'',`<div class="range-control" data-slider-control>${defaultLabel}<input type="range" data-tactile-range data-global="${key}" aria-label="${label}" aria-describedby="${key}-default" min="${min}" max="${max}" step="${step}" value="${draft[key]}"><span class="range-default-tick" style="--range-default-position:${defaultPosition}" aria-hidden="true"></span>${sliderValueMarkup({id:`${key}-value`,label,value:draft[key],unit})}</div>`);
 }).join('');
 const appearance=field('Position','',selectControl('position','Position',['Top left','Top right','Bottom left','Bottom right'],draft.position))+ranges+field('Show Redunar branding','Shows the Ribbon label or the Telemetry header.',switchControl('branding','Show Redunar branding',draft.branding!==false,'global',draft.preset===FPS_ONLY));
 return overlaySettings({preview:overlayPreview(),draft,shown:effectiveMetrics(draft.preset||'Compact',draft.metrics),metricNames,swatches,visibility,recording,appearance,live:active()});
}
function globalReplay() {
 if(!loaded.replayPreferences&&!replayPreferences)return emptyPanel('Recording preferences unavailable',errors.replayPreferences||'Loading preferences…')+button('Retry','reload-replay-preferences');

 const folder=replayPreferences?.resolved_directory||'Loading replay folder…';
 return `<div class="context-grid capture-grid"><div><section class="panel controls-panel"><h2>Capture defaults</h2>${field('Instant replay','Buffers automatically for supported games launched through Redunar or configured Steam launch options. Clear shortcuts to prevent keyboard activation.','<span data-replay-mode>Automatic</span>')}${field('Recording mode','',frameRateControl())}${field('Quality preset','Next game launch',selectControl('quality','Quality preset',['Efficient','Balanced','High'],draft.quality))}${field('File format','Next saved clip',selectControl('format','File format',['MKV','MP4'],draft.format))}${field('Initial save duration <span class="auto-saved-label">Auto-saved</span>','Selected when the replay save control opens','<select aria-label="Replay menu initial duration" data-replay-preference="initial-duration">'+durations.map(d=>`<option value="${d}" ${d===Number(replayPreferences?.initial_save_duration_seconds||30)?'selected':''}>${d<60?d+' seconds':d/60+(d===60?' minute':' minutes')}</option>`).join('')+'</select>')}${field('Replay folder <span class="auto-saved-label">Auto-saved</span>','Future clips are saved below this directory',`<span class="path-value">${escape(folder)}</span>`)}<div class="replay-pref-actions"><button class="button" data-action="change-replay-folder">Change folder</button>${button('Use default folder','reset-replay-folder',false,replayPreferences?.custom_save_parent?'':'disabled')}</div>${field('Dismiss menu on outside click <span class="auto-saved-label">Auto-saved</span>','Close the in-game Replay menu when you click outside it',switchControl('outside','Dismiss menu on outside click',replayPreferences?.close_overlay_on_outside_click===true,'replay-preference',!native||!replayPreferences||busy))}</section></div><section class="context-panel recording-panel"><h2>Microphone recording</h2>${field('Record microphone <span class="auto-saved-label">Auto-saved</span>','Include your voice in saved clips. Applies on the next game launch.',switchControl('microphone','Record microphone',replayPreferences?.microphone_mode!=='off','replay-preference',!native||!replayPreferences||busy||Boolean(activeSession?.launch_locked)||active()))}${microphoneInputMarkup()}${microphoneControlsMarkup(replayPreferences?.microphone_gain_db,icon)}</section></div>`;
}
function microphoneInputMarkup() {
 return microphoneSelector(microphoneDevices,replayPreferences,Boolean(activeSession?.launch_locked)||Boolean(active()),errors.microphoneDevices,Boolean(microphoneInputsPending));
}
function refreshMicrophoneInputField() {
 const field=$('.microphone-device');if(!field)return;
 const template=document.createElement('template');template.innerHTML=microphoneInputMarkup();
 const next=template.content.firstElementChild,select=field.querySelector('select'),nextSelect=next.querySelector('select');
 // Discovery owns only the input choices/feedback. Keep the field, focusable
 // controls and surrounding recording draft mounted while it completes.
 if(select.innerHTML!==nextSelect.innerHTML)select.replaceChildren(...nextSelect.childNodes);
 select.disabled=nextSelect.disabled;
 field.toggleAttribute('data-refreshing',Boolean(microphoneInputsPending&&microphoneInputsLoaded));
 field.querySelector('[data-action="reload-microphone-devices"]').disabled=next.querySelector('[data-action="reload-microphone-devices"]').disabled;
 const help=field.querySelector('p'),nextHelp=next.querySelector('p');if(help.textContent!==nextHelp.textContent)help.textContent=nextHelp.textContent;help.hidden=nextHelp.hidden;
 if(!microphoneInputsPending||!microphoneInputsLoaded){
  const previous=field.querySelector('.microphone-device-status'),status=next.querySelector('.microphone-device-status');
  if(previous?.outerHTML!==status?.outerHTML){previous?.remove();if(status)field.append(status);}
 }
 enhancePrecisionSelects(field);updateObservedElements();
}
function reloadMicrophoneInputs() {
 if(microphoneInputsPending)return microphoneInputsPending;
 microphoneInputsPending=Promise.resolve().then(async()=>{
  try{microphoneDevices=await call('microphone_inputs');delete errors.microphoneDevices;}
  catch(error){microphoneDevices=[];errors.microphoneDevices=message(error);}
  finally{microphoneInputsPending=null;microphoneInputsLoaded=true;refreshMicrophoneInputField();}
 });
 refreshMicrophoneInputField();
 return microphoneInputsPending;
}
function frameRateControl() {
 const selected=Number(draft.fps);
 const options=[[60,'60 FPS'],[240,'Variable FPS']].map(([value,label])=>`<option value="${value}" ${value===selected?'selected':''}>${label}</option>`).join('');
 return `<div class="frame-rate-control"><select data-choice-switcher aria-label="Recording mode" data-global="fps">${options}</select></div>`;
}
function globalShortcuts() {
 const labels=['Open replay menu',...durations.map(d=>`Save last ${d<60?`${d} seconds`:`${d/60} minute${d===60?'':'s'}`}`)];
 return `<section class="panel shortcuts-panel"><div class="section-heading"><div><h2>Replay shortcuts</h2><p>Keyboard shortcuts work while Redunar is running, even when its window is hidden.</p></div><div class="heading-actions">${shortcutBadge()}${button('Retry activation','retry-shortcuts',false,'hidden')}${button('Clear all shortcuts','clear-shortcuts')}</div></div><div class="shortcut-rows">${labels.map((label,i)=>field(label,'',`<input readonly title="Click or press Enter to record. Escape cancels. Delete clears." class="shortcut-input" aria-label="${label}" data-shortcut="${i}" value="${escape(draftShortcuts[i])}" spellcheck="false">`)).join('')}</div><p class="small-note" id="shortcut-feedback">${escape(shortcutStatus?.message||shortcutStatus?.last_action||'')}</p></section>`;
}
function aggregateTimelinePoints(points,duration) {
 if(points.length<3)return points;
 const bucketCount=Math.min(96,Math.max(24,Math.round(Math.sqrt(points.length)*2)));
 const buckets=Array.from({length:bucketCount},()=>[]);
 points.forEach(point=>{
  const bucket=Math.min(bucketCount-1,Math.max(0,Math.floor(point.x/Math.max(1,duration)*bucketCount)));
  buckets[bucket].push(point);
 });
 return buckets.filter(bucket=>bucket.length).map(bucket=>{
  const values=bucket.map(point=>point.value).sort((a,b)=>a-b);
  const middle=Math.floor(values.length/2);
  const value=values.length%2?values[middle]:(values[middle-1]+values[middle])/2;
  return {x:bucket.reduce((sum,point)=>sum+point.x,0)/bucket.length,value};
 });
}
function sessionHistory(){
 return historyPage.markup(sessions,{loaded:loaded.history,error:errors.history});
}
function updateCardMarkup() {
 return updateCard(updateStatus,{native,busy,restartBlocked:Boolean(active()||activeSession?.launch_locked),pending:refreshFeedback.pending('updates')?null:pendingUpdateAction});
}
function refreshUpdateCard() {
 runningVersion=updateStatus?.current_version||runningVersion;
 const sidebar=$('.build-label');
 const sidebarMarkup=updateSidebar(updateStatus,{version:runningVersion,pending:pendingUpdateAction});
 if(sidebar.updateMarkup!==sidebarMarkup){sidebar.innerHTML=sidebarMarkup;sidebar.updateMarkup=sidebarMarkup;const badge=$('.sidebar-update-badge',sidebar);const label=`Settings · Version ${runningVersion}${badge?' · '+badge.getAttribute('aria-label'):''}`;$('.settings-link').setAttribute('aria-label',label);$('.settings-link').removeAttribute('title');}
 const card=$('[data-update-card]');if(!card)return;
 const markup=updateCardMarkup();
 // Keep controls and focus intact when polling has not changed the visible state.
 if(card.updateMarkup!==markup){card.innerHTML=markup;card.updateMarkup=markup;}
}
async function executeUpdate(command,args={}) {
 try {
  const result=await call(command,args);
  if(command==='restart_redunar'){notify('Restarting Redunar…');return;}
  else updateStatus={...updateStatus,...result,operation_issue:command==='install_update'&&result.state!=='restart-needed'};
  notify(updateStatus.message);
 } catch(error) {
  updateStatus={...updateStatus,state:'error',message:message(error)};
  reportActionError(error);
 } finally {if(command!=='restart_redunar'||updateStatus?.state==='error')pendingUpdateAction=null;}
}
async function performUpdate(command,pending,args={}) {
 if(busy||pendingUpdateAction)return;
 pendingUpdateAction=pending;
 await perform(()=>executeUpdate(command,args));
}
async function saveGlobalProfileDraft() {
 if(!globalProfileChanged())return;
 const pendingShortcuts=[...draftShortcuts],previousShortcuts=[...shortcuts],previousMap={...savedShortcutMap};
 // A non-Custom preset still needs a valid saved metric selection.
 const profile=draft.preset!=='Custom'&&!draft.metrics.length?{...draft,metrics:defaults.metrics}:draft;
 const saved=await call('save_global_settings',{input:profilePayload(profile,savedShortcutMap),expectedRevision:globalRevision});
 acceptGlobal(saved,draftPanelPreset);
 // A profile save must not silently accept an independent shortcut draft.
 draftShortcuts=pendingShortcuts;shortcuts=previousShortcuts;savedShortcutMap=previousMap;
 try{storageStatus=await call('replay_storage_status');delete errors.storage;}catch(error){storageStatus=null;errors.storage=message(error);}
 return saved;
}
function shortcutDraftPayload() {
 const next=Object.fromEntries([['overlay',draftShortcuts[0]],...durations.map((d,i)=>[String(d),draftShortcuts[i+1]])].filter(([,value])=>value.trim()));
 const normalized=Object.values(next).map(v=>v.replaceAll(' ','').toLowerCase());
 if(new Set(normalized).size!==normalized.length)throw new Error('Use a different shortcut for each action.');
 return next;
}
async function saveShortcutDraft() {
 if(!globalShortcutsChanged())return;
 const next=shortcutDraftPayload();
 const result=await call('save_shortcuts',{shortcuts:next,expected:savedShortcutMap});
 savedShortcutMap={...result.values.shortcuts};shortcuts=[savedShortcutMap.overlay||'',...durations.map(d=>savedShortcutMap[d]||'')];draftShortcuts=[...shortcuts];
 try{shortcutStatus=await call('activate_shortcuts');if(!Object.keys(next).length)return 'All shortcuts cleared. Save replays from the app.';
 return shortcutStatus.state==='Active'?'Shortcuts saved and activated.':shortcutStatus.state==='Starting'?'Shortcuts saved. Starting the shortcut helper…':'Shortcuts saved. '+(shortcutStatus.message||'Activation pending.');}
 catch(error){shortcutStatus=await call('shortcut_status').catch(()=>shortcutStatus);return `Shortcuts saved. Activation failed: ${message(error)}`;}
}
async function saveGameProfileDraft(gameId) {
 const value=games.find(g=>g.id===gameId);if(!gameProfileChanged(value))return;
 if(game()?.id===gameId)gameProfileEditor.validate();
 const saved=await call('save_game_profile',{gameId,values:overridePayload(value.overrides),expectedRevision:value.revision});
 gameProfileEditor.saved(gameId);
 acceptGames(saved.games,gameId);
 return saved;
}
const hasRestartDrafts=()=>globalProfileChanged()||globalShortcutsChanged()||games.some(gameProfileChanged);

function requestUpdateRestart() {
 if(busy||active()||activeSession?.launch_locked||updateStatus?.state!=='restart-needed')return;
 if(!hasRestartDrafts()){performUpdate('restart_redunar','restarting');return;}
 modal('Unsaved changes',restartConfirmationContent(),'confirm');
}
async function finishDraftRestart(save) {
 if(busy||active()||activeSession?.launch_locked||updateStatus?.state!=='restart-needed')return;
 await perform(async()=>{
  if(save){
   // Validate all shortcut assignments before making any persistent writes.
   if(globalShortcutsChanged())shortcutDraftPayload();
   await saveGlobalProfileDraft();await saveShortcutDraft();
   for(const id of games.filter(gameProfileChanged).map(g=>g.id))await saveGameProfileDraft(id);
  }
  // A session may have started while these asynchronous saves were pending.
  if(active()||activeSession?.launch_locked)throw new Error('End the session to restart.');
  if(!save){
   discardGlobalDraft();
   for(const g of games){gameProfileEditor.discard(g.id);g.overrides={...savedGameOverrides.get(g.id)};g.revision=g.savedRevision??g.revision;}
  }
  $('#dialog').close();pendingUpdateAction='restarting';updateObservedElements();
  await executeUpdate('restart_redunar');
 });
}
function settings() {
 const logStatus=diagnosticDisplayStatus();
 const preferenceRow=(title,description,key,checked,extra='')=>`<div class="settings-option"><div class="settings-option-main"><div class="settings-option-copy"><h3>${title}</h3><p>${description}</p></div>${switchControl(key,title,checked,'preference',!native||!loaded.preferences||busy)}</div>${extra}</div>`;
 return heading('Settings')+
`<div class="settings-grid settings-page">
 <section id="software-updates" class="panel controls-panel updates-panel" tabindex="-1" aria-labelledby="software-updates-heading"><div class="updates-heading"><h2 id="software-updates-heading">Software updates</h2></div><div data-update-card>${updateCardMarkup()}</div><div class="update-preferences">${field('Check on startup','',switchControl('automatic-updates','Check for updates automatically',preferences.automaticUpdates!==false,'preference',!native||!loaded.preferences||busy))}</div></section>
 <section class="panel settings-preferences"><div class="settings-card-heading"><h2>Preferences</h2></div>
  ${preferenceRow('Close to tray','Keep Redunar running when you close the window.','tray',preferences.tray===true)}
  ${preferenceRow('Debug log','Record diagnostic logs for troubleshooting. Logs may include game names and session details.','diagnostic-log',preferences.diagnosticLog===true,`<p id="diagnostic-log-status" class="settings-option-note" ${logStatus?'':'hidden'}>${escape(logStatus)}</p>${preferences.diagnosticLogPath?`<button class="button settings-log-action" type="button" data-action="open-diagnostic-log-folder">Open log folder</button>`:''}`)}
 </section>
</div>`;
}

// Size the filter controls against the clip rail, which also changes when
// the sidebar collapses or the player moves above it.
const filterLayout=new ResizeObserver(entries=>requestAnimationFrame(()=>{
 for(const {target,contentRect} of entries){
  if(!target.isConnected)continue;
  const panel=target.querySelector('.clip-filter-panel');
  if(!panel)continue;
  const wide=contentRect.width>=320;
  if(wide===panel.hasAttribute('data-wide'))continue;
  panel.toggleAttribute('data-wide',wide);
  panel.querySelector('summary').hidden=wide;
  setDisclosureOpen(panel,wide||clipFilters.game!=='all'||clipFilters.date!=='all',{immediate:true});
 }
}));
function render() {
 const favoritesLeft=$('.favorites')?.scrollLeft||0;

 historyPage.dispose();
 const samePage=document.body.dataset.page===route();
 const filters=samePage?['clip-search'].map(id=>[id,document.getElementById(id)?.value]).filter(([,value])=>value):[];
 const rails=samePage?['.clip-list'].map(selector=>[selector,$(selector)?.scrollTop??0]):[];
 closePrecisionSelect();
 resetPlayback();
 const current=route();
 const navigationPages=visiblePages();
 const valid=[...navigationPages.map(p=>p[0]),'settings'].includes(current)?current:'overview';
 if(current==='replay'&&valid==='overview')history.replaceState(null,'','#overview');
 const navigation=$('#navigation'),navigationSignature=JSON.stringify(navigationPages);
 // Keep keyboard focus in navigation when the workspace updates.
 if(navigation.dataset.pages!==navigationSignature){
  navigation.innerHTML=navigationPages.map(([id,label])=>`<a href="#${id}" aria-label="${label}" class="nav-link ${valid===id?'active':''}" ${valid===id?'aria-current="page"':''}>${icon(id)}<span>${label}</span>${id==='global'?'<i class="nav-unsaved-marker" aria-hidden="true" hidden></i>':''}${id==='replay'?`<span class="nav-count">${clips.length}</span>`:''}</a>`).join('');
  navigation.dataset.pages=navigationSignature;
 }
 for(const [id,label] of navigationPages){
  const link=navigation.querySelector(`a[href="#${id}"]`),active=valid===id;
  link.classList.toggle('active',active);link.setAttribute('aria-label',label);
  if(active)link.setAttribute('aria-current','page');else link.removeAttribute('aria-current');
 }
 const clipCount=navigation.querySelector('.nav-count');if(clipCount)clipCount.textContent=String(clips.length);
 $('.settings-link').classList.toggle('active',valid==='settings');
 const restoreControls=retainControlGroups(workspace,samePage);
 document.body.dataset.page=valid;
 document.documentElement.dataset.page=valid;
 workspace.innerHTML=({overview,library,global:globalSettings,replay,history:sessionHistory,settings}[valid])();
 restoreControls();
 const favorites=$('.favorites');
 if(favorites)favorites.scrollLeft=favoritesLeft;
 document.title=`Redunar — ${pages.find(p=>p[0]===valid)?.[1] || 'Settings'}`;
 if(valid==='history')historyPage.mount(workspace);
 filterLayout.disconnect();
 if(valid==='replay'&&$('.clip-browser'))filterLayout.observe($('.clip-browser'));
 visibleClips.bind(valid==='replay'?$('.clip-list'):null);
 microphonePanel.mount(valid==='library'?document.createDocumentFragment():workspace);
 gameMicrophonePanel.mount(valid==='library'?workspace:document.createDocumentFragment());
 listeningVolume.mount(workspace);
 if(valid==='replay'){loadVideo();scheduleClipThumbnails();}
 if(valid==='overview')scheduleClipThumbnails();
 if(!['overview','replay'].includes(valid))clipPreviews.request([]);
 if(valid==='global')updateHud();else if(valid==='library'&&libraryTab==='profile')gameProfileEditor.redraw();else updateOverlayEditor(workspace);
 if(native&&valid==='global'&&globalTab==='replay'&&!microphoneInputsLoaded)void reloadMicrophoneInputs();
 updateObservedElements();
 const ready=valid==='global'?loaded.global:valid==='library'?loaded.catalog:true;
 if(!native||!ready)workspace.querySelectorAll('button[data-action],input,select').forEach(el=>{if(!native||!el.dataset.action?.startsWith('reload'))el.disabled=true;});
 for(const [id,value] of filters){const input=document.getElementById(id);if(input){input.value=value;input.dispatchEvent(new Event('input',{bubbles:true}));}}
 for(const [selector,top] of rails){const rail=$(selector);if(rail)rail.scrollTop=top;}
 enhancePrecisionSelects(workspace);updatePrecisionSliders(workspace);refreshWorkspacePresentation();
 if(valid==='settings'&&focusUpdatesOnRender){focusUpdatesOnRender=false;$('#software-updates').scrollIntoView({block:'nearest'});$('#software-updates').focus({preventScroll:true});}
 if(valid==='library'){loadGameArtwork(workspace,call);if(native&&loaded.catalog){installation.refresh();refreshSteamReminder();}}
 if(valid==='global'&&!loaded.global)workspace.insertAdjacentHTML('afterbegin',`<p class="connection-warning">${escape(errors.global||'Loading your saved defaults…')}</p>`);
}
function notify(text,options) { return showToast(text,options); }
function modal(title,body,kind='standard') {
 $('#dialog-error').hidden=true;$('#dialog-error').textContent='';
 $('#dialog .dialog-head').innerHTML=dialogHeader(title,kind);$('#dialog-body').innerHTML=body;
 $('#dialog').setAttribute('aria-labelledby','dialog-title');$('#dialog-title').setAttribute('tabindex','-1');$('#dialog-title').setAttribute('autofocus','');$('#dialog').showModal();enhancePrecisionSelects($('#dialog'));$('#dialog-title').focus({preventScroll:true});
}
function submitSteam(form,changes,when){
 if(busy)return;
 perform(async()=>{
  const dialog=$('#dialog');
  form.inert=true;
  const submit=form.querySelector('[type=submit]'),label=submit.textContent;
  submit.textContent=when==='restart'?'Restarting Steam…':'Applying…';
  try{
   const pending=await call('change_steam_integration',{changes,when});
   if(form.isConnected)dialog.close();
   notify(when==='cancel'?'Pending changes cancelled.':pending?'Steam changes queued.':'Steam launch options updated.');
  }finally{form.inert=false;submit.textContent=label;refreshSteamReminder();}
 });
}
async function launchSelectedGame(target){
 const g=game();
 if(!g)return;
 const skip=target.dataset.action==='launch-without-integration';
 if(skip){
  $('#dialog').close();
  if(target.dataset.gameId!==g.id||Number(target.dataset.appId)!==g.steam_app_id)return;
 }else if(nativeSteam(g)){
  const state=await steamState(call);
  if(!target.isConnected||game()?.id!==g.id||$('#dialog').open)return;
  if(state.error&&!new Map(state.saved).has(g.steam_app_id)){
   modal('Could not check Steam launch options',`<p>${escape(state.error)}</p><div class="dialog-actions"><button class="button" type="button" data-close>Close</button></div>`,'warning');
   return;
  }
  if(needsSteamSetup(g,state)){
   modal('Set up Steam integration?',`<p>Enable the overlay, performance metrics and Instant Replay for ${escape(g.name)}.</p>
    <div class="dialog-actions">
     <button class="button" type="button" data-close>Cancel</button>
     <button class="button" type="button" data-action="launch-without-integration" data-game-id="${escape(g.id)}" data-app-id="${escape(g.steam_app_id)}">Launch without Redunar</button>
     <button class="button primary" type="button" data-action="manage-steam" data-game-id="${escape(g.id)}">Set up Steam</button>
    </div>`);
   return;
  }
 }
 try { await call('launch_game',{gameId:g.id,withoutIntegration:skip?g.steam_app_id:null}); }
 catch(error){installation.refresh();modal('Game could not start',`<p class="small-note">${escape(message(error))}</p><div class="dialog-actions"><button class="button" type="button" data-close>Done</button></div>`,'warning');return;}
 await refreshRuntime();render();
 notify(skip?'Launch requested without capture.':'Launch requested. Waiting for capture and Replay status.');
}
function openSteamManager(target){
 const only=game()?.id;
 if(!only||target.dataset.gameId&&target.dataset.gameId!==only)return;
 perform(async()=>{
  const state=await steamState(call);
  if(!target.isConnected||game()?.id!==only||target.dataset.gameId&&!$('#dialog').open)return;
  await manageSteam(games,state,modal,submitSteam,only,{call,playing:Boolean(active()||activeSession?.launch_locked)});
 });
}
function selectClip(id){
 if(id===selectedClip||!clips.some(item=>item.id===id))return;
 selectedClip=id;
 // Leave the rail, focused card, filter and save-duration control mounted.
 reloadSelectedClip();
 document.querySelectorAll('[data-clip]').forEach(button=>{
  const selected=button.dataset.clip===id;
  button.setAttribute('aria-pressed',String(selected));
  button.closest('.clip-card').classList.toggle('selected',selected);
 });
 scheduleClipThumbnails();
}
function reloadSelectedClip(){
 const viewport=$('.window-content'),top=viewport?.scrollTop??0;
 resetPlayback();
 $('#replay-selection').innerHTML=replaySelection(clip());
 loadVideo();
 // Replacing a loaded player with its pending state changes its height.
 // Preserve the workspace position instead of following browser anchoring.
 if(viewport)viewport.scrollTop=top;
}
function scheduleClipThumbnails(){
 // Coalesce a render/scroll burst without restarting a delay on every event.
 // Cache reads should start on the next task, rather than after an idle wait.
 if(thumbnailLoadTimer!==null)return;
 thumbnailLoadTimer=setTimeout(()=>{thumbnailLoadTimer=null;if(['overview','replay'].includes(route()))loadClipThumbnails();},0);
}
function updateHud() {
 const validation=$('#metric-validation');if(validation)validation.textContent=draft.preset==='Custom'&&!draft.metrics.length?'Select at least one metric to save a Custom layout.':'';
 const branding=$('input[data-global="branding"]');
 if(branding)branding.disabled=draft.preset===FPS_ONLY;
 const hud=$('#hud');
 if(hud){
  const palette=overlayPalettes[draft.palette]||overlayPalettes.Redunar;
  hud.innerHTML=hudContent();hud.hidden=!draft.overlay;hud.dataset.position=draft.position;hud.dataset.preset=draft.preset||'Compact';hud.dataset.layout=draft.layout||'Telemetry';
  hud.style.setProperty('--hud-telemetry-width',`${telemetryWidth(effectiveMetrics(draft.preset,draft.metrics))}px`);hud.style.setProperty('--hud-scale',draft.scale/100);hud.style.setProperty('--hud-ribbon-width',`${ribbonWidth()}px`);hud.style.setProperty('--hud-opacity',draft.opacity/100);
  [['--hud-accent',palette[0]],['--hud-panel',palette[1]],['--hud-text',palette[2]],['--hud-muted',palette[3]],['--hud-border',palette[4]]].forEach(([key,value])=>hud.style.setProperty(key,value));
  const selectedLayout=selectedOverlayLayout(draft);
  document.querySelectorAll('.layout-grid button[data-layout]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.layout===selectedLayout)));
  document.querySelectorAll('[data-palette]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.palette===draft.palette)));
  if($('#overlay-palette-name'))$('#overlay-palette-name').textContent=draft.palette||'Redunar';
  for(const key of ['edgeSpacing','scale','opacity'])updatePrecisionSlider($(`input[type="range"][data-global="${key}"]`));
 }
 updateOverlayEditor();
 updateDirtyActionButtons();
}
function syncMetricToggles() {
 const fpsOnly=draft.preset===FPS_ONLY;
 document.querySelectorAll('button[data-preset]').forEach(button=>{
  const selected=button.dataset.preset===draft.preset;
  button.setAttribute('aria-pressed',String(selected));button.disabled=fpsOnly;button.tabIndex=selected?0:-1;
 });
 const custom=draft.preset==='Custom';
 const shown=new Set(effectiveMetrics(draft.preset||'Compact',draft.metrics));
 document.querySelectorAll('[data-metric]').forEach(input=>{input.checked=shown.has(input.dataset.metric);input.disabled=!custom;});
}

function selectInformationPreset(next) {
 if(draft.preset===FPS_ONLY||!panelPresets.includes(next))return;
 if(next==='Custom' && draft.preset!=='Custom')draft.metrics=effectiveMetrics(draft.preset||'Compact',draft.metrics);
 draft.preset=next;
 syncMetricToggles();updateHud();
}

function discardGlobalDraft() {
 draft=structuredClone(defaults);
 draftPanelPreset=savedPanelPreset;
 draftShortcuts=[...shortcuts];
}

function acceptGlobal(result, rememberedPanelPreset=savedPanelPreset) {
 defaults=mapDefaults(result); globalRevision=result.revision;defaultsConflict=false;
 savedPanelPreset=panelPreset(defaults,rememberedPanelPreset);
 draft=structuredClone(defaults);
 draftPanelPreset=savedPanelPreset;
 savedShortcutMap={...result.values.shortcuts};
 shortcuts=[savedShortcutMap.overlay||'',...durations.map(d=>savedShortcutMap[d]||'')];
 draftShortcuts=[...shortcuts]; loaded.global=true;
}
function acceptGames(records,committedId=null) {
 const saved=mapGames(records);
 games=mergeGameDrafts(saved,games,savedGameOverrides,committedId);loaded.catalog=true;
 savedGameOverrides=new Map(saved.map(item=>[item.id,{...item.overrides}]));
 if(!game())selectedGame=games[0]?.id??null;
}
let clipFolderGeneration=0;
async function switchReplayFolder(parent){
 const preferences=await call('set_replay_save_parent',{parent});
 clipFolderGeneration++;
 replayPreferences=preferences;
 clearClipTrashFeedback();
 clips=[];selectedClip=null;clipInventorySeen=false;loaded.clips=false;loadedClipRevision=null;storageStatus=null;
 render();
 const refreshed=await reloaders['reload-clips']();
 render();
 notify(refreshed?(parent?'Replay folder saved.':'Replay folder reset to default.'):'Replay folder saved. Could not load clips. Try refreshing.',refreshed?{}:{type:'error'});
}
let arrivingClipIds=new Set(),clipInventorySeen=false;
function acceptClips(records) {
 const previous=new Map(clips.map(item=>[item.id,item]));
 clips=mapClips(records).map(item=>{
  const cached=previous.get(item.id);
  if(cached&&item.identity&&cached.identity===item.identity&&cached.bytes===item.bytes&&cached.modified_unix_ns===item.modified_unix_ns){
   for(const key of ['thumbnail','duration','metadata','metadataDetailed'])if(Object.hasOwn(cached,key))item[key]=cached[key];
   // In-flight thumbnail and metadata callbacks retain the original object.
   if(sameData(cached,item))return cached;
  }
  return item;
 });
 arrivingClipIds=new Set(clipInventorySeen?clips.filter(item=>!previous.has(item.id)).map(item=>item.id):[]);
 clipInventorySeen=true;
 loaded.clips=true;
 if(!clip())selectedClip=clips[0]?.id??null;
}
function thumbnailDataUri(bytes) {
 const values=bytes instanceof Uint8Array?bytes:Array.isArray(bytes)?Uint8Array.from(bytes):null;
 if(!values||!values.length)return null;
 let binary='';
 for(let offset=0;offset<values.length;offset+=0x8000)binary+=String.fromCharCode(...values.subarray(offset,offset+0x8000));
 return `data:image/jpeg;base64,${btoa(binary)}`;
}
function loadClipThumbnails() {
 if(!native)return;
 // Keep the replay page responsive while FFmpeg creates previews. The rail
 // only shows a few cards at once, so prioritize those and the selected clip.
 const visible=visibleClips.ids();
 const prioritized=[selectedClip,...(route()==='overview'?clips.slice(0,3).map(item=>item.id):visible)].filter((id,index,array)=>id&&array.indexOf(id)===index);
 clipPreviews.request(prioritized.map(id=>clips.find(item=>item.id===id)).filter(Boolean));
}
function updateClipMetadata(item){
 if(!clips.includes(item))return;
 for(const card of document.querySelectorAll('[data-clip],[data-recent-clip]')){if((card.dataset.clip||card.dataset.recentClip)!==item.id)continue;const badge=card.querySelector('[data-clip-duration]');if(badge){badge.textContent=time(item.duration);badge.removeAttribute('title');}}
 if(item.id===selectedClip){const specs=$('#clip-video-specs'),meta=item.metadata;if(specs&&meta?.width&&meta?.height)specs.textContent=`${meta.width} × ${meta.height}${meta.fps?' · '+measurement(meta.fps,1)+' avg recorded FPS':''}`;}
}
function updateClipThumbnail(item){
 if(!clips.includes(item))return;
 const source=item.thumbnail;
 const failed=()=>{
  if(!clips.includes(item)||item.thumbnail!==source)return;
  // Keep a failed preview unavailable across filter/list redraws. A changed
  // file identity can request a fresh thumbnail through the normal loader.
  item.thumbnail='';
  const video=$('#clip-video');if(item.id===selectedClip&&video?.getAttribute('poster')===source)video.removeAttribute('poster');
 };
 if(item.id===selectedClip&&item.thumbnail){const video=$('#clip-video');if(video)video.poster=item.thumbnail;}
 if(route()==='overview'&&item.thumbnail){const card=Array.from(document.querySelectorAll('[data-recent-clip]')).find(card=>card.dataset.recentClip===item.id);mountClipThumbnail(card?.querySelector('.recent-thumbnail'),item.thumbnail,'',failed);return;}
 if(route()!=='replay'||!clips.includes(item)||!item.thumbnail)return;
 const button=Array.from(document.querySelectorAll('[data-clip]')).find(button=>button.dataset.clip===item.id);
 const thumbnail=button?.querySelector('.thumbnail');
 mountClipThumbnail(thumbnail,item.thumbnail,`Thumbnail for ${clipTitle(item)}`,failed);
}

// Compare normalized data before replacing a live panel. Shared thumbnails
// and metadata compare by identity without serializing media or timelines.
function sameData(a,b){
 if(a===b)return true;
 if(!a||!b||typeof a!=='object'||typeof b!=='object')return false;
 if(Array.isArray(a))return Array.isArray(b)&&a.length===b.length&&a.every((value,i)=>sameData(value,b[i]));
 const keys=Object.keys(a);
 return !Array.isArray(b)&&keys.length===Object.keys(b).length&&keys.every(key=>Object.hasOwn(b,key)&&sameData(a[key],b[key]));
}
async function readSection(section, command, accept, current=()=>true) {
 try { const result=await call(command); if(!current())return false;accept(result); delete errors[section]; return true; }
 catch(error) {
  if(!current())return false;
  errors[section]=message(error); loaded[section]=false;
  // Retain the last inventory and selection through a transient read failure.
  if(section==='history')sessions=[];
  return false;
 }
}

function controlState(element,name,value){const next=Boolean(value);if(element[name]!==next)element[name]=next;}
function updateHistoryRefreshButton() {
 for(const button of workspace.querySelectorAll('[data-action="reload-history"]'))controlState(button,'disabled',!native||busy||Boolean(historyRead)||refreshFeedback.pending('history'));
}

function updateDirtyActionButtons() {
 const discard=$('[data-action="discard-global"]');
 const saveGlobal=$('[data-action="save-global"]');
 const profileChanged=globalProfileChanged(),shortcutsChanged=globalShortcutsChanged();
 // Read retained drafts even when the settings page is not mounted.
 const globalLink=$('#navigation a[href="#global"]');
 if(globalLink){
  const changed=profileChanged||shortcutsChanged;
  const marker=globalLink.querySelector('.nav-unsaved-marker');if(marker.hidden!==!changed)controlState(marker,'hidden',!changed);
  const label='Global settings'+(changed?', unsaved changes':'');
  if(globalLink.getAttribute('aria-label')!==label)globalLink.setAttribute('aria-label',label);setControlHint(globalLink,label);
 }
 refreshContext();
 const dirtyTabs=dirtyGlobalTabs(draft,defaults,shortcutsChanged);
 const changedKey=k=>draftFieldChanged(draft,defaults,k);
 dirtyTabs.metrics=['preset','metrics','captureMetrics'].some(changedKey);
 dirtyTabs.overlay=['overlay','layout','palette','branding','position','edgeSpacing','scale','opacity'].some(changedKey)||selectedOverlayLayout(draft)!==selectedOverlayLayout(defaults);
 document.querySelectorAll('.global-tabs [data-global-tab]').forEach(tab=>markTabChanges(tab,dirtyTabs[tab.dataset.globalTab]));
 const feedback=$('#global-save-feedback');if(feedback){const text=globalDraftFeedback(draft,defaults,shortcutsChanged,globalTab);if(feedback.textContent!==text)feedback.textContent=text;}
 if(discard)controlState(discard,'disabled',busy||!(profileChanged||shortcutsChanged));
 if(saveGlobal){
  const currentChanged=globalTab==='shortcuts'?shortcutsChanged:profileChanged;
  const invalidCustom=globalTab!=='shortcuts'&&draft.preset==='Custom'&&!draft.metrics.length;
  if(saveGlobal.disabled!==Boolean(busy||!currentChanged||invalidCustom))saveGlobal.disabled=busy||!currentChanged||invalidCustom;
 }
 const saveGame=$('[data-action="save-game"]');
 const gameChanged=gameProfileChanged(game());
 const currentRow=$('.pinned-list [data-pinned-game][aria-pressed=true] small');
 if(currentRow&&game())currentRow.textContent=gameChanged?'Unsaved changes':game().launcher;
 for(const row of document.querySelectorAll('[data-pinned-game]'))row.classList.toggle('has-draft',row.querySelector('small').textContent==='Unsaved changes');
 const reset=$('[data-action="reset-game"]');
 if(reset)controlState(reset,'disabled',!gameProfileEditor.canReset());
 if(saveGame)controlState(saveGame,'disabled',busy||!gameChanged||!gameProfileEditor.valid());
 const discardGame=$('[data-action="discard-game"]');if(discardGame)controlState(discardGame,'disabled',busy||!gameChanged);
 const gameState=$('#game-save-state');if(gameState){const text=gameChanged?`Unsaved changes · ${game().name}`:'All changes saved';if(gameState.textContent!==text)gameState.textContent=text;}
 const globalBar=$('.settings-save-bar');if(globalBar){const hidden=!(profileChanged||shortcutsChanged);if(globalBar.hidden!==hidden)controlState(globalBar,'hidden',hidden);}
 const gameBar=$('.game-save-bar');if(gameBar&&gameBar.hidden!==!gameChanged)controlState(gameBar,'hidden',!gameChanged);
 const visibleBar=$('.change-save-bar:not([hidden])');
 const barKey=visibleBar?(visibleBar===globalBar?'global':`game:${selectedGame}`):null;
 // Retain the logical owner across re-renders: polling, further edits and tab
 // changes must not replay entry motion while the same draft bar stays visible.
 if(visibleBar&&barKey!==visibleSaveBarKey)visibleBar.classList.add('save-bar-enter');
 visibleSaveBarKey=barKey;
 const unsaved=String(!!visibleBar);if(document.body.dataset.unsaved!==unsaved)document.body.dataset.unsaved=unsaved;
}
function updateObservedElements() {
 gameProfileEditor.update(modules);
 microphonePanel.update();
 gameMicrophonePanel.update();
 updateOverlaySessionState(Boolean(active()));
 const libraryGuide=$('#library-start-guide');if(libraryGuide){const hidden=!showLibraryStartGuide();if(libraryGuide.hidden!==hidden)controlState(libraryGuide,'hidden',hidden);}
 updateDirtyActionButtons();
 refreshUpdateCard();
 for(const el of document.querySelectorAll('[data-module-status]')){
  const value=modules?.[el.dataset.moduleStatus],label=el.dataset.moduleLabel;
  const text=(label?label+' · ':'')+moduleText(value),className='pill '+moduleClass(value);
  if(el.textContent!==text)el.textContent=text;
  if(el.className!==className)el.className=className;
 }
 const replayDot=$('#replay-status-dot');if(replayDot){const status=replayStatusCopy(runtime).statusClass;if(replayDot.dataset.status!==status)replayDot.dataset.status=status;}
 const replayBadge=$('#settings-replay-phase');
 if(replayBadge){const text=runtime?.phase||'Status unavailable';if(replayBadge.textContent!==text)replayBadge.textContent=text;}
 for(const badge of document.querySelectorAll('[data-shortcut-status]')){
  const text=shortcutText(shortcutStatus?.state),className=`pill ${shortcutClass(shortcutStatus?.state)}`;
  if(badge.textContent!==text)badge.textContent=text;
  if(badge.className!==className)badge.className=className;
 }
 const retryShortcuts=$('[data-action="retry-shortcuts"]');
 if(retryShortcuts){controlState(retryShortcuts,'hidden',!canRetryShortcuts(shortcutStatus,shortcuts));controlState(retryShortcuts,'disabled',!native||busy);}
 const shortcutFeedback=$('#shortcut-feedback');
 if(shortcutFeedback){const text=shortcutStatus?.message||shortcutStatus?.last_action||'';if(shortcutFeedback.textContent!==text)shortcutFeedback.textContent=text;}
 const microphone=$('[data-replay-preference="microphone"]');
 if(microphone){controlState(microphone,'checked',replayPreferences?.microphone_mode!=='off');controlState(microphone,'disabled',!native||!replayPreferences||busy||Boolean(activeSession?.launch_locked)||active());}
 const microphoneSource=$('[data-microphone-source]');if(microphoneSource){controlState(microphoneSource,'disabled',!native||!replayPreferences||busy||Boolean(microphoneInputsPending)||replayPreferences.microphone_mode==='off'||Boolean(activeSession?.launch_locked)||Boolean(active()));enhancePrecisionSelects(microphoneSource.parentElement);}
 const outside=$('[data-replay-preference="outside"]');if(outside){controlState(outside,'checked',replayPreferences?.close_overlay_on_outside_click===true);controlState(outside,'disabled',!native||!replayPreferences||busy);}
 const refreshInputs=$('[data-action="reload-microphone-devices"]');
 if(refreshInputs)controlState(refreshInputs,'disabled',!native||!replayPreferences||busy||replayPreferences.microphone_mode==='off'||Boolean(activeSession?.launch_locked)||Boolean(active())||Boolean(microphoneInputsPending)||refreshFeedback.pending('inputs'));
 updateHistoryRefreshButton();
 for(const button of workspace.querySelectorAll('[data-refresh-key=catalog],[data-refresh-key=clips]')){
  controlState(button,'disabled',!native||busy||refreshFeedback.pending(button.dataset.refreshKey));
 }
 refreshFeedback.sync(workspace);
 const logStatus=$('#diagnostic-log-status');
 if(logStatus){const text=diagnosticDisplayStatus();if(logStatus.textContent!==text)logStatus.textContent=text;if(logStatus.hidden!==!text)controlState(logStatus,'hidden',!text);}
 const tray=$('[data-preference="tray"]');
 if(tray){controlState(tray,'checked',preferences.tray===true);controlState(tray,'disabled',!native||!loaded.preferences||busy);}
 const automaticUpdates=$('[data-preference="automatic-updates"]');
 if(automaticUpdates){controlState(automaticUpdates,'checked',preferences.automaticUpdates!==false);controlState(automaticUpdates,'disabled',!native||!loaded.preferences||busy);}
 const diagnosticLog=$('[data-preference="diagnostic-log"]');
 if(diagnosticLog){controlState(diagnosticLog,'checked',preferences.diagnosticLog===true);controlState(diagnosticLog,'disabled',!native||!loaded.preferences||busy);}
 for(const updateAction of document.querySelectorAll('[data-action="check-for-updates"], [data-action="install-update"]'))controlState(updateAction,'disabled',!native||busy||Boolean(pendingUpdateAction));
 const restart=$('[data-action="restart-redunar"]');if(restart)controlState(restart,'disabled',!native||busy||Boolean(pendingUpdateAction)||Boolean(active())||Boolean(activeSession?.launch_locked));

 const idle=sessionStatusKnown&&(!activeSession||activeSession.phase==='Idle'&&!activeSession.can_end&&!activeSession.launch_locked);
 const banner=$('.session-banner');
 if(banner){
  for(const node of banner.querySelectorAll('#session-phase,.session-end,.session-footer'))controlState(node,'hidden',idle);
  controlState($('#session-idle-help'),'hidden',!idle||showLibraryStartGuide());
 }
 const replayCopy=replayStatusCopy(runtime);
 if(banner&&idle&&runtime?.phase==='Inactive'&&!runtime.pending_reason&&replayCopy.statusClass==='pending'){
  replayCopy.title='Instant Replay';
  replayCopy.detail='Starts automatically with supported games.';
 }
 const values={
  'session-timer':time(activeSession?.elapsed_seconds),
  'session-profile':activeSession?.profile_label==='Session profile'?'Session settings':activeSession?.profile_label||'Settings unavailable',
  'session-captures':activeSession?.captures_saved==null?'Clip count unavailable':`${activeSession.captures_saved} ${activeSession.captures_saved===1?'clip':'clips'} saved`,
  'session-features':sessionFeaturesLabel(activeSession?.feature_summary),
  'ram-used':hardware?.ram_used_bytes==null?'—':(hardware.ram_used_bytes/1073741824).toFixed(1)+' GiB',
  'ram-available':hardware?.ram_used_bytes!=null&&hardware?.ram_total_bytes!=null?`${Math.max(0,(hardware.ram_total_bytes-hardware.ram_used_bytes)/1073741824).toFixed(1)} GiB free`:'',
  'vram-available':hardware?.vram_used_bytes!=null&&hardware?.vram_total_bytes!=null?`${Math.max(0,(hardware.vram_total_bytes-hardware.vram_used_bytes)/1073741824).toFixed(1)} GiB free`:'',
  'ram-total':hardware?.ram_total_bytes==null?'Total memory unavailable':`${(hardware.ram_total_bytes/1073741824).toFixed(1)} GiB total`,
  'vram-total':hardware?.vram_total_bytes==null?'Total memory unavailable':`${(hardware.vram_total_bytes/1073741824).toFixed(1)} GiB total`,
  'overview-chart-label':overviewMetric==='fps'?'Frame rate':'Frame time',
  'GPU-temp':hardware?.gpu_temperature_celsius==null?'—':measurement(hardware.gpu_temperature_celsius)+'°C',
  'CPU-temp':hardware?.cpu_temperature_celsius==null?'—':measurement(hardware.cpu_temperature_celsius)+'°C',
  'GPU-load':measurement(hardware?.gpu_utilization_percent), 'CPU-load':measurement(hardware?.cpu_utilization_percent),
  'GPU-model':hardware?.gpu_model||'Unavailable', 'CPU-model':hardware?.cpu_model||'Unavailable',
  'GPU-clock':hardware?.gpu_clock_mhz==null?'Clock —':`${measurement(hardware.gpu_clock_mhz)} MHz`,
  'CPU-clock':'Clock —',
  'vram-used':hardware?.vram_used_bytes==null?'—':(hardware.vram_used_bytes/1073741824).toFixed(1)+' GiB',
  'session-note':activeSession?.message||'',
  'session-name':idle?'No active game':activeSession?.game||'', 'session-phase':({Idle:'No session running',Launching:'Starting game',Running:'Running',Ending:'Ending session',Ended:'Session ended'})[activeSession?.phase]||activeSession?.phase||(sessionStatusKnown?'No session running':'Session status unavailable'),
  'replay-status-title':replayCopy.title, 'replay-phase':runtime?.can_save?'':replayCopy.detail, 'replay-buffer':runtime?measurement(runtime.buffered_seconds)+' s buffered':'—', 'replay-frame-count':runtime?`${runtime.received_frame_count||0} received · ${runtime.encoded_packet_count||0} encoded · ${['Buffering','Saving'].includes(runtime.phase)?runtime.audio_active?'audio active':runtime.audio_packet_count>0?'audio stalled':'audio waiting':'audio inactive'}`:'—',
  'overview-replay-status':replayCopy.statusClass==='ready'?replayCopy.detail:replayCopy.title,
 };
 for(const [id,text] of Object.entries(values)){ const el=document.getElementById(id);if(el&&el.textContent!==text)el.textContent=text; }
 for(const [id,value] of [['GPU',hardware?.gpu_utilization_percent],['CPU',hardware?.cpu_utilization_percent],['GPU-temperature',hardware?.gpu_temperature_celsius],['CPU-temperature',hardware?.cpu_temperature_celsius],['ram',hardware?.ram_total_bytes?hardware.ram_used_bytes/hardware.ram_total_bytes*100:0],['vram',hardware?.vram_total_bytes?hardware.vram_used_bytes/hardware.vram_total_bytes*100:0]]){
  const bar=document.getElementById(id+'-meter'),width=`${clamp(value||0,0,100)}%`;
  if(bar&&bar.style.width!==width)bar.style.width=width;
 }
 const shortcut=$('#save-replay-shortcut');
 if(shortcut){
  const effectiveBindings=runtime?.save_shortcuts??savedShortcutMap;
  const assignment=effectiveBindings[$('#save-duration')?.value]||'';
  if(shortcut.textContent!==assignment)shortcut.textContent=assignment;controlState(shortcut,'hidden',!assignment);
  const button=$('[data-action="save-replay"]');
  if(button){const duration=Number($('#save-duration')?.value)||30,title=`Save last ${duration} seconds · ${assignment?'Saved shortcut: '+assignment:'No shortcut assigned'}`;setControlHint(button,title);}
  // Reserve the longest saved assignment across durations so selecting an
  // unassigned duration doesn't move the adjacent save controls.
  const slot=shortcut.parentElement;
  const characters=Math.max(0,...durations.map(duration=>String(effectiveBindings[duration]||'').length));
  controlState(slot,'hidden',characters===0);
  if(slot.style.getPropertyValue('--shortcut-characters')!==String(characters))slot.style.setProperty('--shortcut-characters',String(characters));
 }
 // Compare source markup with the last source markup, not serialized DOM:
 // WebKit normalizes SVG and would otherwise replace unchanged status nodes.
 const summary=$('#session-capture-summary');if(summary){const content=captureSummary(runtime,{idle:banner&&idle});if(summary.captureMarkup!==content){summary.innerHTML=content;summary.captureMarkup=content;}}
 const end=$('[data-action="end-session"]');if(end){const hidden=!active();if(end.hidden!==hidden)controlState(end,'hidden',hidden);}
 const save=$('[data-action="save-replay"]');if(save){
  controlState(save,'disabled',!native||busy||!runtime?.can_save);
  const saving=replaySavePending||runtime?.phase==='Saving',label=save.querySelector('[data-replay-save-label]');
  if(save.getAttribute('aria-busy')!==String(saving))save.setAttribute('aria-busy',String(saving));
  const text=saving?'Saving…':Date.now()<replaySavedUntil?'Saved':'Save replay';
  if(label&&label.textContent!==text)label.textContent=text;
 }
 const launch=$('[data-action="launch-game"]');
 if(launch){
  const status=installation.status(game()?.id);
  controlState(launch,'disabled',!native||busy||Boolean(activeSession?.launch_locked)||active()||status!=='installed');
  const note=$('#game-installation-note');
  const text=status==='not_installed'?'Not installed':status==='unknown'?'Installation status unavailable':status==='checking'?'Checking installation…':'';
  if(note.textContent!==text)note.textContent=text;
  controlState(note,'hidden',status==='installed');
 }
 const observed=activeSession?.measurements;
 for(const [id,value] of Object.entries({'live-fps':observed?.average_fps,'live-frame-time':observed?.frame_time_ms,'live-low':observed?.one_percent_low_fps,'live-lowest':observed?.point_one_percent_low_fps})){
  const el=document.getElementById(id),text=measurement(value,id==='live-frame-time'?1:0);if(el&&el.firstChild.nodeValue!==text)el.firstChild.nodeValue=text;
 }
 const plot=$('#live-chart');
 const currentGame=activeSession?.game||'';
 if(liveTimeline.game!==currentGame){liveTimeline={game:currentGame,revision:null,values:[],times:[]};}
 const revision=observed?.revision??null;
 if(revision!==null&&revision!==liveTimeline.revision){
  liveTimeline.revision=revision;
  const newest=(observed?.frame_intervals_ns||[]).findLast(n=>Number.isFinite(n)&&n>0);
  if(newest!==undefined){liveTimeline.values.push(newest/1e6);liveTimeline.times.push(performance.now());if(liveTimeline.values.length>LIVE_TIMELINE_LIMIT){liveTimeline.values.shift();liveTimeline.times.shift();}}
 }
 if(plot){
  const renderedRevision=`${liveTimeline.game}/${liveTimeline.revision??'empty'}/${liveTimeline.values.length}/${overviewMetric}`;
  if(plot.dataset.revision!==renderedRevision){plot.dataset.revision=renderedRevision;plot.innerHTML=chart(overviewMetric==='fps'?liveTimeline.values.map(value=>1000/value):liveTimeline.values,overviewMetric==='fps'?'FPS':'ms','recent frame-time timeline');}
 }
}
const refreshRuntime=latestRuntimeRefresh(readRuntime);
async function readRuntime() {
 if(!native)return;
 const refreshDisplay=Date.now()-lastDisplayRefresh>=10000;
 if(refreshDisplay)lastDisplayRefresh=Date.now();
 const displayRefresh=refreshDisplay?call('replay_display_capability').catch(()=>displayCapability):null;
 const results=await Promise.allSettled([call('daemon_status'),call('replay_runtime_status'),call('session_status'),call('module_statuses'),call('shortcut_status')]);
 const oldDisplay=JSON.stringify(displayCapability);
 hardware=results[0].status==='fulfilled'&&results[0].value.available?results[0].value:null;
 preferences.diagnosticLogStatus=results[0].status==='fulfilled'?results[0].value.diagnostic_log_status:undefined;
 const previousRuntime=runtime;
 runtime=results[1].status==='fulfilled'?results[1].value:null;
 if(runtime?.storage_full&&!previousRuntime?.storage_full)notify(runtime.failure,{type:'error'});
 if(previousRuntime?.storage_full&&runtime?.phase==='Buffering'&&!runtime.failure)notify('You can save replays again.');
 if(Number.isSafeInteger(runtime?.completed_save_revision))observedSaveRevision=runtime.completed_save_revision;
 const sessionStatus=results[2].status==='fulfilled'?results[2].value:null;
 sessionStatusKnown=Boolean(sessionStatus);
 activeSession=visibleSession(sessionStatus);
 // A completed session can disappear from Overview before History reloads.
 if(Number.isSafeInteger(sessionStatus?.history_revision))observedHistoryRevision=sessionStatus.history_revision;
 modules=results[3].status==='fulfilled'?results[3].value:null;
 shortcutStatus=results[4].status==='fulfilled'?results[4].value:shortcutStatus;
 if(displayRefresh)displayCapability=await displayRefresh;
 const connectionStatus=$('#connection-status');
 if(connectionStatus){const text=results[0].value?.read_only?'Another Redunar app is open · read-only':results.slice(0,4).every(r=>r.status==='rejected')?'Backend unavailable':'Production backend';if(connectionStatus.textContent!==text)connectionStatus.textContent=text;}
 updateObservedElements();
 if(route()==='global'&&JSON.stringify(displayCapability)!==oldDisplay)render();
 // History includes full session timelines. Read them only on that page.
 if(!document.hidden&&route()==='history'&&!historyRead&&(!loaded.history||(observedHistoryRevision!==null&&observedHistoryRevision!==lastLoadedHistoryRevision))){
  const oldError=errors.history;
  const loadedHistory=await reloaders['reload-history']();
  if(route()==='history'&&(loadedHistory||errors.history!==oldError))render();
 }
 // A successful initial clip inventory already includes revision zero.
 if(loaded.clips&&!errors.clips&&loadedClipRevision===null&&observedSaveRevision===0)loadedClipRevision=0;
 if(observedSaveRevision!==null&&loadedClipRevision!==observedSaveRevision){
  const completed=loadedClipRevision!==null&&observedSaveRevision>loadedClipRevision;
  const refreshed=await reloaders['reload-clips']();
  presentClipInventory();
  if(refreshed&&completed){
   replaySavedUntil=Date.now()+2000;clearTimeout(replaySavedTimer);
   replaySavedTimer=setTimeout(updateObservedElements,2000);updateObservedElements();
   notify('Replay saved.',{type:'success'});
  }
 }
}
async function checkUpdatesOnStartup() {
 if(!native||startupUpdateCheckStarted||preferences.automaticUpdates!==true)return;
 startupUpdateCheckStarted=true;
 try {
  const status=await call('check_for_updates');
  updateStatus=status;
  if(status.state==='available')notify('Update available. Open Settings to install it.');
  if(status.state==='handoff')notify('Update installation is unconfirmed. Open Settings for details.');
  if(status.state==='restart-needed')notify('Update installed. Fully quit and reopen Redunar.');
 } catch(error) {
  updateStatus={current_version:'',state:'error',message:message(error),latest_version:null,package_kind:null,asset_name:null};
 }
}
const pollDelay=()=>['overview','replay'].includes(route())?1000:2500;
const reportRuntimeError=error=>notify(message(error),{type:'error'});
let defaultsConflict=false;
function reportActionError(error) {
 if(/reload defaults|reload before saving/i.test(message(error))&&loaded.global){
  defaultsConflict=true;
  if(route()==='global')render();
 }
 const feedback=$('#dialog-error');
 if($('#dialog').open){feedback.textContent=message(error);feedback.hidden=false;feedback.focus();}
 else notify(message(error),{type:'error'});
}

function showTrashConfirmation(item) {
 if(busy||!item)return;
 modal('Move to trash bin?',`<form id="trash-clips-form" class="compact-clip-form"><input type="hidden" name="fileNames" value="${escape(JSON.stringify([item.id]))}"><div class="trash-confirm-content"><strong>${escape(clipTitle(item))}</strong><p>Trashed clips can be restored from the trash bin.</p></div><div class="dialog-actions"><button class="button" type="button" data-close>Cancel</button><button class="button primary" type="submit">Move to trash bin</button></div></form>`,'warning');
}
async function restoreTrashedClips(fileNames) {
 if(!fileNames.length)return;
 perform(async()=>{await call('restore_replay_clips',{fileNames});lastTrashed=lastTrashed.filter(id=>!fileNames.includes(id));if(!lastTrashed.length){clearTimeout(clipTrashFeedbackTimer);clipTrashFeedbackTimer=null;}await reloaders['reload-clips']();if($('#dialog').open)$('#dialog').close();render();notify('Clips restored.');});
}

// A late manual read must never overwrite a newer write.
let writeRevision=0;
async function perform(action) {
 if(busy)return;
 writeRevision++;busy=true;document.body.classList.add('native-busy');updateObservedElements();
 $('#dialog-error').hidden=true;$('#dialog-error').textContent='';
 try { await action(); }
 catch(error){ reportActionError(error); }
 finally { busy=false;document.body.classList.remove('native-busy');updateObservedElements(); }
}
async function performToggle(input,action) {
 const focused=document.activeElement===input;
 input.setAttribute('aria-busy','true');
 try{await perform(action);}
 finally{
  input.removeAttribute('aria-busy');
  if(focused&&input.isConnected&&!input.disabled&&document.activeElement===document.body)input.focus({preventScroll:true});
 }
}
function markExportSaving(state) {
 clearTimeout(state.timer);state.timer=null;state.saving=true;
 const button=$('[data-export-cancel]');
 if(button){button.disabled=true;button.textContent='Saving…';}
 const feedback=$('#dialog-error');feedback.hidden=true;feedback.textContent='';
 const output=$('#clip-export-output');if(output)output.textContent='Saving clip';
}
async function cancelClipExport(generation=exportGeneration) {
 const state=exportCancellation;
 if(!exporting||generation!==exportGeneration||!state||state.saving||state.pending||state.sent)return;
 clearTimeout(state.timer);state.timer=null;
 state.pending=true;
 const button=$('[data-export-cancel]'),feedback=$('#dialog-error');
 if(button){button.disabled=true;button.textContent='Cancelling…';}
 feedback.hidden=true;feedback.textContent='';
 try {
  // Cancellation must not wait for a successful (or even resolved) status read.
  await call('cancel_clip_export');
  if(!exporting||generation!==exportGeneration)return;
  state.sent=true;
 } catch(error) {
  if(!exporting||generation!==exportGeneration)return;
  if(state.saving||message(error)==='The clip is already being saved'){
   markExportSaving(state);return;
  }
  if(message(error)==='No clip export is running') {
   // The native async command may not have been polled/admitted yet. Retain
   // this intent without depending on status, and never retry into another job.
   state.timer=setTimeout(()=>{void cancelClipExport(generation);},250);
   return;
  }
  if(button?.isConnected){button.disabled=false;button.textContent='Retry cancellation';}
  feedback.textContent=`Cancellation could not be requested: ${message(error)}. Retry cancellation.`;
  feedback.hidden=false;
 } finally { state.pending=false; }
}
function showExportProgress(context) {
 const body=$('#dialog-body');if(!body)return;
 $('#dialog-title').textContent=context.options?.compression?'Compressing clip':'Exporting clip';
 body.innerHTML=clipExportProgressView(context);
 const close=$('#dialog [data-close]');if(close)close.disabled=true;
}
async function pollClipExport(generation) {
 if(!exporting||generation!==exportGeneration)return;
 try {
  const status=await call('clip_export_status');
  if(!exporting||generation!==exportGeneration)return;
  if(exportCancellation.saving&&status.phase!=='saving')return;
  if(status.phase==='saving')markExportSaving(exportCancellation);
  const progress=clamp(Number(status.progress)||0,0,100),bar=$('#clip-export-progress'),label=$('#clip-export-percent');
  if(bar)bar.value=progress;if(label)label.textContent=`${Math.round(progress)}%`;
  const output=$('#clip-export-output');if(output)output.textContent=clipExportProgressLabel(status);
 } catch {
  if(exporting&&generation===exportGeneration){const output=$('#clip-export-output');if(output)output.textContent=exportCancellation.saving?'Saving clip':'Export status unavailable. You can still cancel.';}
 }
 if(exporting&&generation===exportGeneration)exportPollTimer=setTimeout(()=>pollClipExport(generation),250);
}
async function runClipExport(request,destination) {
 if(exporting||busy)return;
 const {fileName,start,end,outputName,automaticName,options}=request;
 exporting=true;exportCancellation={saving:false,pending:false,sent:false,timer:null};busy=true;updatePlayerUi();showExportProgress(request);
 const generation=++exportGeneration;
 try {
  // Dispatch the native export before any poll or subsequent Cancel gesture.
  const pendingExport=call('export_replay_clip',{fileName,startSeconds:start,endSeconds:end,outputName,automaticName,options});
  pollClipExport(generation);
  const result=await pendingExport;
  // Retire outstanding polls and admission retries before refreshing the list.
  ++exportGeneration;clearTimeout(exportPollTimer);markExportSaving(exportCancellation);
  $('#clip-export-output').textContent='Refreshing clips…';
  await reloaders['reload-clips']();selectedClip=result.file_name;
  $('#dialog').close();render();modal(options.compression?'Clip compressed':'Clip exported',exportCompleteContent({fileName:result.file_name,destination:result.destination||destination,duration:preciseTime(result.duration_seconds),size:`${(result.bytes/1000000).toFixed(2)} MB`}),'success');
 } catch(error) {
  $('#dialog').close();modal(/cancelled/i.test(message(error))?'Export cancelled':'Export failed',`<p>${escape(message(error))}</p>${clipExportForm({...request,retry:true})}`,'warning');
  bindClipExportForm($('#trim-export-form'),updatePrecisionSlider);
 } finally {
  exporting=false;clearTimeout(exportCancellation?.timer);exportCancellation=null;busy=false;clearTimeout(exportPollTimer);exportPollTimer=null;
  const close=$('#dialog [data-close]');if(close)close.disabled=false;
  updateObservedElements();updatePlayerUi();
 }
}
const reloaders={
 'reload-games':()=>readSection('catalog','catalog_games',acceptGames),
 'reload-clips':async(current=()=>true)=>{
  // Acknowledge only the revision known before the read. A save committed
  // during this request must still trigger a subsequent inventory refresh.
  const revision=observedSaveRevision;
  const generation=clipFolderGeneration;
  // Wait for both reads before changing the selected clip. The displayed
  // player must still own any action taken while storage status is pending.
  let favorites=pendingFavorites.size?-1:favoriteRevision;
  let [inventory,storage]=await Promise.allSettled([call('replay_clips'),call('replay_storage_status')]);
  // A favorite can finish while either read is pending. Re-read only the
  // inventory after the write so a stale row cannot undo the confirmed star.
  while(favorites!==favoriteRevision){
   favorites=favoriteRevision;
   await Promise.allSettled(pendingFavorites.values());
   if(generation!==clipFolderGeneration||!current())return false;
   [inventory]=await Promise.allSettled([call('replay_clips')]);
  }
  if(generation!==clipFolderGeneration||!current())return false;
  if(storage.status==='fulfilled'){storageStatus=storage.value;delete errors.storage;}
  else{storageStatus=null;errors.storage=message(storage.reason);}
  try{
   if(inventory.status==='rejected')throw inventory.reason;
   acceptClips(inventory.value);
   delete errors.clips;loadedClipRevision=revision;
   return true;
  }catch(error){
   errors.clips=message(error);loaded.clips=false;
   return false;
  }
 },
 'reload-history':()=>{
  if(historyRead)return historyRead;
  // Acknowledge only the revision observed before requesting the inventory.
  const revision=observedHistoryRevision;
  historyRead=readSection('history','session_history',data=>{
   sessions=mapSessions(data);loaded.history=true;
  }).then(success=>{if(success)lastLoadedHistoryRevision=revision;return success;})
    .finally(()=>{historyRead=null;updateHistoryRefreshButton();});
  updateHistoryRefreshButton();
  return historyRead;
 },
 'reload-global':()=>readSection('global','global_settings',acceptGlobal),
 'reload-preferences':()=>readSection('preferences','app_preferences',data=>{preferences.tray=data.close_to_tray;preferences.automaticUpdates=data.automatic_updates!==false;preferences.diagnosticLog=data.diagnostic_log===true;preferences.diagnosticLogPath=data.diagnostic_log_path||null;preferences.diagnosticLogStatus=data.diagnostic_log_status;loaded.preferences=true;}),
 'reload-replay-preferences':()=>readSection('replayPreferences','replay_preferences',data=>{replayPreferences=data;loaded.replayPreferences=true;}),
};
document.addEventListener('pointerup',event=>player.pointerToggle(event));
document.addEventListener('pointerdown',event=>{
 const resizeHandle=event.target.closest?.('[data-resize-direction]');
 if(!resizeHandle||!appWindow||event.button!==0)return;
 event.preventDefault();
 appWindow.startResizeDragging(resizeHandle.dataset.resizeDirection).catch(error=>notify(`Window resize failed: ${message(error)}`));
});
document.addEventListener('click',event=>{
 const windowControl=event.target.closest('[data-window-action]');
 if(windowControl){
  if(!appWindow)return;
  const action=windowControl.dataset.windowAction;
  const request=action==='minimize'?appWindow.minimize():action==='maximize'?appWindow.toggleMaximize():appWindow.close();
  request.catch(error=>notify(`Window action failed: ${message(error)}`));
  return;
 }
 if(player.timelineClick(event))return;
 closeOtherMenus(event.target);
 const target=event.target.closest('button,a');if(!target)return;
 const menu=target.closest(libraryMenus);
 if(menu){menu.querySelector('summary').focus({preventScroll:true});setDisclosureOpen(menu,false);}
 if(target.classList.contains('skip-link')){event.preventDefault();workspace.focus();return;}
 if(target.hasAttribute('data-export-cancel')){void cancelClipExport();return;}
 if(target.hasAttribute('data-close')){if(exporting||$('#dialog form[inert]'))return;closePrecisionSelect();$('#dialog').close();return;}
 if(target.hasAttribute('data-pick-folder')){const input=target.closest('form').elements.namedItem('parent');target.disabled=true;call('pick_replay_folder').then(path=>{if(path)input.value=path;}).catch(error=>notify(message(error),{type:'error'})).finally(()=>{target.disabled=false;if(target.isConnected)target.focus({preventScroll:true});});return;}
 if(target.dataset.pickExecutable){
  if(!native)return;
  const input=target.closest('form')?.elements?.namedItem(target.dataset.pickExecutable);
  target.disabled=true;
  call('pick_executable').then(path=>{if(path&&input)input.value=path;}).catch(error=>notify(message(error),{type:'error'})).finally(()=>{target.disabled=false;});
  return;
 }
 if(target.dataset.deleteClip||target.dataset.action==='delete-selected-clip'){
  const item=target.dataset.deleteClip?clips.find(c=>c.id===target.dataset.deleteClip):clip(); if(!item)return;
  showTrashConfirmation(item);return;
 }
 if(target.dataset.recentClip){selectedClip=target.dataset.recentClip;return;}
 if(target.dataset.action==='reload-microphone-devices'){
  if(!native||!replayPreferences||busy||replayPreferences.microphone_mode==='off'||activeSession?.launch_locked||active())return;
  const focused=document.activeElement===target;
  void refreshFeedback.run('inputs',async()=>{await reloadMicrophoneInputs();return !errors.microphoneDevices;},{settled:()=>{if(focused&&route()==='global'&&document.activeElement===document.body)$('[data-refresh-key=inputs]:not(:disabled)')?.focus({preventScroll:true});}}).catch(reportActionError);return;
 }
 if(target.dataset.action==='reload-history'){
  if(!native||busy||historyRead)return;
  let focused=document.activeElement===target;
  void refreshFeedback.run('history',async()=>{
   const previous=sessions,ready=loaded.history;
   const success=await reloaders['reload-history']();
   if(route()==='history'){
    const active=document.activeElement,rowFocused=active?.matches('[data-session-index]');
    focused=focused&&(active===document.body||active?.dataset.action==='reload-history');
    if(!success||!ready||!sameData(previous,sessions))render();
    if(rowFocused)$('[data-session-index][aria-pressed=true]')?.focus({preventScroll:true});
   }
   return success;
  },{settled:()=>{if(focused&&route()==='history'&&document.activeElement===document.body)$('[data-action=reload-history]:not(:disabled)')?.focus({preventScroll:true});}}).catch(reportActionError);return;
 }
 if(target.dataset.favoriteClip||target.dataset.action==='favorite-selected-clip'){const item=target.dataset.favoriteClip?clips.find(c=>c.id===target.dataset.favoriteClip):clip();if(item)saveClipDetails(item,{favorite:!item.favorite},target).catch(error=>notify(message(error),{type:'error'}));return;}
 if(target.dataset.clipScope){clipFilters.favorites=target.dataset.clipScope==='favorites';refreshClipRail();return;}
 if(target.dataset.removeClipFilter){clipFilters[target.dataset.removeClipFilter]='all';syncClipFilterFields();refreshClipRail();return;}
 if(target.dataset.action==='clear-clip-filters'){clipFilters={search:'',game:'all',date:'all',sort:'newest',favorites:false};const search=$('#clip-search');if(search)search.value='';syncClipFilterFields();refreshClipRail();return;}
 if(target.dataset.action==='edit-clip-filename'){const c=clip();if(c)modal('Edit filename',`<form id="clip-filename-form"><label class="form-label">Filename<input name="newFileName" required maxlength="240" value="${escape(clipFilenameStem(c.file_name))}"></label><input type="hidden" name="fileName" value="${escape(c.file_name)}"><div class="dialog-actions"><button class="button" type="button" data-close>Cancel</button><button class="button primary" type="submit">Rename file</button></div></form>`);return;}
 if(target.dataset.clip){selectClip(target.dataset.clip);return;}
 if(target.dataset.action==='retry-clip'){reloadSelectedClip();return;}

 if(target.dataset.overviewView){overviewMetric=target.dataset.overviewView;document.querySelectorAll('[data-overview-view]').forEach(el=>{const selected=el.dataset.overviewView===overviewMetric;el.classList.toggle('active',selected);el.setAttribute('aria-pressed',String(selected));});updateObservedElements();refreshWorkspacePresentation();return;}
 if(target.dataset.preset){if(!busy&&loaded.global)selectInformationPreset(target.dataset.preset);return;}
 if(target.matches('button[data-layout]')){
  if(busy||!loaded.global)return;
  draftPanelPreset=selectOverlayLayout(draft,target.dataset.layout,draftPanelPreset);
  syncMetricToggles();updateHud();return;
 }
 if(target.dataset.palette){if(busy||!loaded.global)return;draft.palette=target.dataset.palette;updateHud();return;}
 if(target.dataset.globalTab){if(globalTab===target.dataset.globalTab)return;globalTab=target.dataset.globalTab;if(route()==='global')render();return;}
 if(target.dataset.libraryTab){showLibraryTab(target.dataset.libraryTab);return;}
 if(target.dataset.action==='reset-trim'){player.resetTrim();return;}
 if(target.dataset.player){player.transport(target.dataset.player);return;}
 const action=target.dataset.action;
 const editor=target.closest('.change-save-bar')&&document.activeElement===target?route():null;
 function restoreEditorFocus(){
  if(!editor||route()!==editor||![target,document.body].includes(document.activeElement))return;
  workspace.querySelector('.profile-tabs .active,.global-tabs .active')?.focus({preventScroll:true});
 }
 if(action==='undo-clip-trash'){restoreTrashedClips(lastTrashed);return;}
 if(action==='view-clip-trash'){perform(async()=>{const items=await call('trashed_replay_clips');modal('Trash bin',trashBinMarkup(items));});return;}
 if(action==='delete-trash-clip'||action==='clear-trash-bin'){perform(async()=>{const preview=await call('prepare_trash_deletion',{fileName:action==='clear-trash-bin'?null:target.dataset.fileName});modal('Delete permanently?',trashDeletionMarkup(preview));});return;}
 if(action==='confirm-trash-deletion'){perform(async()=>{
  const result=await call('delete_trashed_replay_clips',{token:target.dataset.token});
  clearClipTrashFeedback();await reloaders['reload-clips']();presentClipInventory();
  modal('Trash bin',trashDeletionResultMarkup(result));
 });return;}

 if(action==='restore-trash-clip'){restoreTrashedClips([target.dataset.fileName]);return;}
 if(action==='show-export-folder'){perform(()=>call('open_replay_folder'));return;}
 if(action==='open-exported-clip'){selectedClip=target.dataset.fileName;$('#dialog').close();render();return;}
 if(action==='open-updates'){event.preventDefault();if(route()==='settings'){$('#software-updates').scrollIntoView({block:'nearest'});$('#software-updates').focus({preventScroll:true});}else{focusUpdatesOnRender=true;location.hash='settings';}return;}
 if(action==='restart-redunar'){requestUpdateRestart();return;}
 if(action==='save-and-restart'||action==='discard-and-restart'){finishDraftRestart(action==='save-and-restart');return;}
 if(action==='clear-shortcuts'){draftShortcuts=Array(9).fill('');render();return;}
 if(!action)return;
 if(action==='retry-shortcuts'){
  perform(async()=>{try{shortcutStatus=await call('activate_shortcuts');notify('Shortcut activation requested.');}finally{shortcutStatus=await call('shortcut_status').catch(()=>shortcutStatus);updateObservedElements();}});return;
 }
 if(action==='check-for-updates'){
  const check=()=>performUpdate('check_for_updates','checking',{refreshPending:true});
  if(target.dataset.refreshKey==='updates'){
   if(busy||pendingUpdateAction)return;
   void refreshFeedback.run('updates',async()=>{
    pendingUpdateAction='checking';
    updateObservedElements();
    await executeUpdate('check_for_updates',{refreshPending:true});
    return updateStatus?.state!=='error';
   }).catch(reportActionError);
  }
  else void check();
  return;
 }
 if(action==='install-update'){
  performUpdate('install_update','installing');return;
 }
 if(action==='merge-defaults'){
  perform(async()=>{
   const fresh=await call('global_settings');
   const edits=Object.entries(draft).filter(([key,value])=>JSON.stringify(value)!==JSON.stringify(defaults[key]));
   const bindings=draftShortcuts.map((value,i)=>value===shortcuts[i]?null:value);
   const panel=draftPanelPreset;
   acceptGlobal(fresh);
   Object.assign(draft,Object.fromEntries(edits));
   if(edits.some(([key])=>key==='preset'))draftPanelPreset=panel;
   draftShortcuts=shortcuts.map((value,i)=>bindings[i]??value);
   defaultsConflict=false;render();notify('Defaults reloaded. Review your unsaved changes.');
  });return;
 }
 if(action==='discard-global'){if(!globalProfileChanged()&&!globalShortcutsChanged())return;discardGlobalDraft();render();restoreEditorFocus();return;}
 if(action==='discard-game'){gameProfileEditor.discard(game().id);game().overrides={...savedGameOverrides.get(game().id)};game().revision=game().savedRevision??game().revision;refreshLibraryDetail();restoreEditorFocus();return;}
 if(action==='reset-game'){
  const g=game();if(!g||target.disabled)return;
  modal('Reset all game settings?',`<p>This restores global settings and clears unsaved edits for <strong>${escape(g.name)}</strong>. Launch settings stay the same.</p><div class="dialog-actions"><button class="button" data-close>Cancel</button>${button('Reset all settings','confirm-profile-reset',true,`data-game-id="${escape(g.id)}"`)}</div>`);return;
 }
 if(action==='confirm-profile-reset'){
  $('#dialog').close();
  if(target.dataset.gameId!==String(game()?.id)||!gameProfileEditor.canReset())return;
  gameProfileEditor.discard(game().id);game().overrides={};refreshLibraryDetail();
  $('.game-more summary')?.focus({preventScroll:true});return;
 }
 if(action==='add-game'){
  modal('Add a game','<form id="add-game-form"><label class="form-label">Game name<input name="name" required maxlength="70" placeholder="Game name"></label><label class="form-label">Program file<div class="picker-field"><input name="exe" required maxlength="4096" placeholder="/absolute/path/to/game"><button class="button" type="button" data-pick-executable="exe">Choose file</button></div></label><p class="small-note">Choose the file that starts the game. Redunar adds it to your library without starting it.</p><div class="dialog-actions"><button class="button" type="button" data-close>Cancel</button><button class="button primary" type="submit">Add game</button></div></form>');return;
 }
 if(action==='edit-launch'){
  const g=game(); if(!g)return;
   const args=launchArguments(g.args||[]);
   modal('Edit launch settings',`<form id="edit-launch-form"><input type="hidden" name="gameId" value="${escape(g.id)}"><input type="hidden" name="expectedRevision" value="${escape(g.launch_revision)}"><label class="form-label">Program file<div class="picker-field"><input name="executable" required maxlength="4096" value="${escape(g.exe)}"><button class="button" type="button" data-pick-executable="executable">Choose file</button></div></label><label class="form-label">Launch arguments <span class="small-note">${args.json?'Keep the JSON array to preserve empty or multiline values.':'One argument per line. Spaces are preserved.'}</span><textarea name="arguments" data-json="${args.json}" rows="4" maxlength="8192">${escape(args.text)}</textarea></label><label class="form-label">Start folder <span class="small-note">Optional working directory.</span><input name="workingDirectory" maxlength="4096" value="${escape(g.workdir||'')}"></label>${!nativeSteam(g)&&g.steam_app_id?'<p class="small-note">Steam launch options require the native Steam client.</p>':''}<div class="dialog-actions"><button class="button" type="button" data-close>Cancel</button><button class="button primary" type="submit">Save launch settings</button></div></form>`);

   return;
 }
 if(action==='remove-game'){
  const g=game(); if(!g)return;
  modal('Remove game from library',`<p>Remove <strong>${escape(g.name)}</strong> from the library?</p><p class="small-note">This removes the saved settings and the details that Redunar uses to identify this game. Your clips and session history stay saved.</p><form id="remove-game-form"><input type="hidden" name="gameId" value="${escape(g.id)}"><div class="dialog-actions"><button class="button" type="button" data-close>Cancel</button><button class="button primary" type="submit">Remove game</button></div></form>`,'warning');return;
 }
 if(action==='review-queued'){
  perform(async()=>{
   const state=await steamState(call);
   if(!target.isConnected)return;
   const pending=orphanedChanges(state);
   if(!pending.length&&state.error)throw Error(state.error);
   if(pending.length)manageSteam([],{...state,pending},modal,submitSteam,null);
   else refreshSteamReminder();
  });return;
 }
 if(action==='manage-steam'){openSteamManager(target);return;}
 if(action==='scan-games'){
  perform(async()=>{showScan(await call('discover_games'),games,await steamState(call),modal);});return;
 }
 if(action==='export'||action==='compress-selected-clip'){
  const selected=clip(),compression=action==='compress-selected-clip';if(!selected)return;
  const {ready:videoReady,duration:playerDuration,start:trimStart,end:trimEnd}=player.range();
  if(!compression&&(!videoReady||!Number.isFinite(playerDuration)||playerDuration<=0||!(trimStart>0||trimEnd<playerDuration))){notify('Trim the clip before exporting.');return;}
  const start=compression?0:trimStart,end=compression?(selected.metadata?.duration_seconds||selected.duration||playerDuration):trimEnd;
  if(!validTrimRange(start,end)){notify('Wait for the clip duration to load.');return;}
  player.pause();
  const options={outputFormat:selected.file_name.toLowerCase().endsWith('.mkv')?'mkv':'mp4',maxSizeMb:null,compression};
  const sourceDuration=videoReady?playerDuration:(selected.metadata?.duration_seconds||selected.duration);
  const exportRoute=route();
  perform(async()=>{
   const outputName=await call('suggest_clip_export_name',{fileName:selected.file_name});
   if(route()!==exportRoute||clip()?.id!==selected.id)return;
   modal(compression?'Compress clip':'Export clip',clipExportForm({fileName:selected.file_name,thumbnail:selected.thumbnail,sourceBytes:selected.bytes,sourceDuration,start,end,selectionStart:trimStart,selectionEnd:trimEnd,outputName,suggestedOutputName:outputName,options}));
   bindClipExportForm($('#trim-export-form'),updatePrecisionSlider);
  });return;
 }
 if(action==='reload-games'&&target.dataset.refreshKey==='catalog'){
  if(busy)return;
  void refreshFeedback.run('catalog',async()=>{
   const previous=games,ready=loaded.catalog,revision=writeRevision;
   const ok=await readSection('catalog','catalog_games',acceptGames,()=>revision===writeRevision&&previous===games);
   if(route()==='library'&&revision===writeRevision){
    if(!ok||!ready||!sameData(previous,games))render();
    else{installation.refresh();refreshSteamReminder();}
   }
   return ok;
  }).catch(reportActionError);
  return;
 }
 if(action==='reload-clips'){
  if(busy||pendingFavorites.size)return;
  void refreshFeedback.run('clips',async()=>{
   const previous=clips,storage=storageStatus,ready=loaded.clips,revision=writeRevision;
   const ok=await reloaders[action](()=>revision===writeRevision&&previous===clips);
   if(revision===writeRevision){
    if(!ok||!ready||!sameData(previous,clips))presentClipInventory();
    else if(!sameData(storage,storageStatus))refreshClipStorage();
   }
   return ok;
  }).catch(reportActionError);
  return;
 }
 perform(async()=>{
  if(reloaders[action]){await reloaders[action]();render();return;}
  if(action==='launch-game'||action==='launch-without-integration')return launchSelectedGame(target);
  if(action==='folder')await call('open_replay_folder');
  if(action==='open-clip-external'){if(!clip())throw new Error('Select a clip first.');await call('open_clip_external',{fileName:clip().file_name});notify('Clip opened in your video player.');}
  if(action==='open-diagnostic-log-folder')await call('open_diagnostic_log_folder');
  if(action==='change-replay-folder'){
   modal('Choose replay folder',`<form id="replay-folder-form"><label class="form-label">Parent directory<div class="picker-field"><input name="parent" aria-label="Parent directory" required maxlength="4096" value="${escape(replayPreferences?.custom_save_parent||'')}" placeholder="/home/you/Videos"><button class="button" type="button" data-pick-folder>Choose folder</button></div></label><p class="small-note">Redunar will create and own a <code>Redunar Replays</code> folder inside this directory. Existing clips stay where they are.</p><div class="dialog-actions"><button class="button" type="button" data-close>Cancel</button><button class="button primary" type="submit">Save folder</button></div></form>`);
  }
  if(action==='reset-replay-folder'){
   await switchReplayFolder(null);
  }
  if(action==='save-game'){
   const saved=await saveGameProfileDraft(game()?.id);if(!saved)return;
   refreshLibraryDetail();restoreEditorFocus();notify(saved.liveNotice||'Game settings saved.');
  }
  if(action==='save-global'){
   if(globalTab==='shortcuts'){
    const notice=await saveShortcutDraft();if(notice)notify(notice);
   }else{
    const saved=await saveGlobalProfileDraft();if(saved)notify(saved.liveNotice||'Global defaults saved.');
   }
   render();restoreEditorFocus();
  }
  if(action==='save-replay'){
   replaySavePending=true;replaySavedUntil=0;clearTimeout(replaySavedTimer);updateObservedElements();
   try {
    await call('save_replay',{durationSeconds:Number($('#save-duration').value)});
    notify('Save requested. The clip will appear when ready.');await refreshRuntime();
   } finally {replaySavePending=false;updateObservedElements();}
  }
  if(action==='end-session'){await call('end_session');await refreshRuntime();notify(activeSession?.message||'Session ended.');render();}
 });
});
document.addEventListener('input',event=>{
 const t=event.target;
 if(t.id==='player-seek'){seekPlayer(Number(t.value));return;}
 if(t.id==='clip-search'){clipFilters.search=t.value;refreshClipRail();}

 if(t.dataset.global){draft[t.dataset.global]=t.type==='checkbox'?t.checked:['fps','edgeSpacing','scale','opacity'].includes(t.dataset.global)?Number(t.value):t.value;updateHud();}
 if(t.dataset.metric){if(busy||!loaded.global||draft.preset!=='Custom')return;draft.metrics=t.checked?[...new Set([...draft.metrics,t.dataset.metric])]:draft.metrics.filter(m=>m!==t.dataset.metric);draft.preset='Custom';const preset=$('[data-global="preset"]');if(preset){preset.value='Custom';enhancePrecisionSelects(workspace);}syncMetricToggles();updateHud();}
 if(t.dataset.shortcut!==undefined){draftShortcuts[Number(t.dataset.shortcut)]=t.value;updateDirtyActionButtons();}

});
document.addEventListener('pointerdown',event=>player.pointerDown(event));
document.addEventListener('pointermove',event=>player.pointerMove(event));
document.addEventListener('pointerup',event=>player.pointerUp(event));
document.addEventListener('pointercancel',()=>player.pointerCancel());
installShortcutCapture(reportActionError);
document.addEventListener('keydown',event=>{if(!event.target.closest('.shortcut-input'))player.keyDown(event);});
document.addEventListener('change',event=>{
 const t=event.target;
 if(t.dataset.clipFilter){clipFilters[t.dataset.clipFilter]=t.type==='checkbox'?t.checked:t.value;refreshClipRail();focusPrecisionSelect($(`[data-clip-filter="${t.dataset.clipFilter}"]`));return;}
 if(t.hasAttribute('data-microphone-source')){if(!native||!replayPreferences||replayPreferences.microphone_mode==='off'||busy||activeSession?.launch_locked||active())return;const source=t.value;t.value=replayPreferences?.microphone_mode==='selected'?replayPreferences.microphone_source:'default';enhancePrecisionSelects(workspace);perform(async()=>{replayPreferences=await call('set_replay_microphone',{mode:source==='default'?'default':'selected',source:source==='default'?null:source});await microphonePanel.suspend();refreshMicrophoneInputField();microphonePanel.resume();notify('Microphone input saved for the next game.');});return;}
 if(t.id==='save-duration'){selectedSaveDuration=Number(t.value);updateObservedElements();return;}
 if(t.dataset.global){
  const key=t.dataset.global;
  if(key==='preset'){selectInformationPreset(t.value);return;}
  draft[key]=t.type==='checkbox'?t.checked:['fps','edgeSpacing','scale','opacity'].includes(key)?Number(t.value):t.value;
  updateHud();
  return;
 }
 if(t.dataset.replayPreference==='microphone'){
  const mode=t.checked?(replayPreferences?.microphone_source?'selected':'default'):'off';
  t.checked=replayPreferences?.microphone_mode!=='off';
  if(!native||!replayPreferences||busy||activeSession?.launch_locked||active())return;
  performToggle(t,async()=>{replayPreferences=await call('set_replay_microphone',{mode,source:replayPreferences.microphone_source||null});await microphonePanel.suspend();refreshMicrophoneInputField();microphonePanel.resume();notify(mode==='off'?'Microphone disabled for new sessions.':'Microphone enabled for new sessions.');});
  return;
 }
 if(t.dataset.replayPreference==='outside'){
  const requested=t.checked;
  t.checked=replayPreferences?.close_overlay_on_outside_click===true;
  if(!native||!replayPreferences||busy)return;
  performToggle(t,async()=>{replayPreferences=await call('set_replay_overlay_behavior',{closeOnOutsideClick:requested});notify(requested?'Replay menu closes on outside click.':'Replay menu stays open until closed.');});
  return;
 }
 if(t.dataset.replayPreference==='initial-duration'){
  const requested=Number(t.value);
  if(!native||!replayPreferences||busy)return;
  perform(async()=>{replayPreferences=await call('set_replay_initial_save_duration',{durationSeconds:requested});render();notify('Replay menu default duration saved.');});
  return;
 }
 if(t.dataset.preference==='tray'){
  const requested=t.checked;
  t.checked=preferences.tray===true;
  if(!native||!loaded.preferences||busy)return;
  performToggle(t,async()=>{
   updateObservedElements();
   const saved=await call('set_close_to_tray',{enabled:requested});
   preferences.tray=saved.close_to_tray;
   notify(preferences.tray?'Close to tray enabled.':'Close to tray disabled.');
  });
  return;
 }
 if(t.dataset.preference==='diagnostic-log'){
  const requested=t.checked;
  t.checked=preferences.diagnosticLog===true;
  if(!native||!loaded.preferences||busy)return;
  performToggle(t,async()=>{
   const saved=await call('set_diagnostic_log',{enabled:requested});
   preferences.diagnosticLog=saved.diagnostic_log===true;
   notify(preferences.diagnosticLog?'Restart Redunar to start debug logging.':'Restart Redunar to stop debug logging.');

  });
  return;
 }
 if(t.dataset.preference==='automatic-updates'){
  const requested=t.checked;
  t.checked=preferences.automaticUpdates!==false;
  if(!native||!loaded.preferences||busy)return;
  performToggle(t,async()=>{
   updateObservedElements();
   const saved=await call('set_automatic_updates',{enabled:requested});
   preferences.automaticUpdates=saved.automatic_updates!==false;
   notify(preferences.automaticUpdates?'Automatic update checks enabled.':'Automatic update checks disabled.');
  });
  return;
 }
 if(t.dataset.override){
  if(t.value==='inherit')delete game().overrides[t.dataset.override];
  else game().overrides[t.dataset.override]=t.value==='On';
  refreshLibraryDetail();focusPrecisionSelect($(`[data-override="${t.dataset.override}"]`));
 }
});
document.addEventListener('submit',event=>{
 if(event.target.id==='clip-filename-form'){event.preventDefault();const form=new FormData(event.target);const item=clips.find(c=>c.id===form.get('fileName'));const name=String(form.get('newFileName')).trim();const newFileName=item?renamedClipFilename(item.file_name,name):'';if(item&&name)perform(async()=>{const result=await call('rename_replay_clip',{fileName:item.file_name,newFileName});const oldId=item.id;item.id=result.file_name;item.file_name=result.file_name;if(selectedClip===oldId)selectedClip=item.id;refreshClipRail();if(selectedClip===item.id){const title=$('[data-selected-clip-title]');if(title)title.textContent=item.file_name;const video=$('#clip-video');if(video){video.setAttribute('aria-label',item.file_name);video.dataset.clipId=item.id;}}$('#dialog').close();notify('File renamed.');});return;}
 if(event.target.id==='trim-export-form'){event.preventDefault();let request;try{request=readClipExportRequest(event.target);}catch(error){reportActionError(error);return;}runClipExport(request,replayPreferences?.resolved_directory);return;}
 if(event.target.id==='trash-clips-form'){event.preventDefault();const fileNames=JSON.parse(String(new FormData(event.target).get('fileNames')));perform(async()=>{await call('move_replay_clips_to_trash',{fileNames});await reloaders['reload-clips']();showClipTrashFeedback(fileNames);$('#dialog').close();render();});return;}
 if(event.target.id==='discovery-form'){
  event.preventDefault();if(busy)return;
  const form=event.target,{selected}=form.selection.read();
  const candidateIds=selected.map(row=>row.value);
  if(!candidateIds.length){reportActionError('Select at least one game to add.');return;}
  const submit=form.querySelector('[type=submit]');
  submit.disabled=true;submit.textContent='Adding…';form.inert=true;
  perform(async()=>{
   acceptGames(await call('import_discovered_games',{candidateIds}));
   selectedGame=games.at(-1)?.id||selectedGame;
   const n=candidateIds.length,added=n+' game'+(n===1?'':'s')+' added to Library.';
   if(form.isConnected)$('#dialog').close();
   render();notify(added);
  }).finally(()=>{form.inert=false;form.selection.update();});
  return;
 }
 if(event.target.id==='edit-launch-form'){event.preventDefault();const form=new FormData(event.target);let args;try{args=readLaunchArguments(String(form.get('arguments')||''),event.target.elements.arguments.dataset.json==='true');}catch(error){reportActionError(error);return;}const workingDirectory=String(form.get('workingDirectory')||'')||null;perform(async()=>{acceptGames(await call('update_game_launch',{gameId:String(form.get('gameId')),executable:String(form.get('executable')),arguments:args,workingDirectory,expectedRevision:String(form.get('expectedRevision'))}));$('#dialog').close();render();notify('Launch settings saved.');});return;}
 if(event.target.id==='remove-game-form'){event.preventDefault();const gameId=String(new FormData(event.target).get('gameId'));perform(async()=>{acceptGames(await call('remove_game',{gameId}));pins=pins.filter(id=>id!==gameId);savePins();selectedGame=games[0]?.id||null;$('#dialog').close();render();notify('Game removed from Library.');});return;}
 if(event.target.id==='replay-folder-form'){event.preventDefault();const parent=String(new FormData(event.target).get('parent')).trim();perform(async()=>{await switchReplayFolder(parent);$('#dialog').close();});return;}
 if(event.target.id!=='add-game-form')return;event.preventDefault();
 const form=new FormData(event.target),name=String(form.get('name')).trim(),executable=String(form.get('exe')).trim();
 perform(async()=>{const added=await call('add_game',{name,executable});acceptGames(added.games);selectedGame=String(added.id);$('#dialog').close();render();notify('Game added to Library.');});
});
$('#dialog').addEventListener('cancel',event=>{if(exporting||$('#dialog form[inert]'))event.preventDefault();});
document.addEventListener('keydown',event=>{
 if(event.key!=='Escape')return;
 const menu=$(':is('+libraryMenus+')[open]:not([data-expanded=false])');
 if(menu){menu.querySelector('summary').focus({preventScroll:true});setDisclosureOpen(menu,false);}
});
window.addEventListener('native-error',event=>{
 if(pendingUpdateAction==='restarting'){
  pendingUpdateAction=null;updateStatus={...updateStatus,state:'error',message:String(event.detail)};
  updateObservedElements();
 }
 notify(event.detail);
});
window.addEventListener('focus',()=>{if(native&&route()==='library'&&loaded.catalog){installation.refresh();refreshSteamReminder();}});
window.addEventListener('hashchange',()=>{
 const focusUpdates=focusUpdatesOnRender;render();
 if(!focusUpdates){workspace.focus({preventScroll:true});scrollRoot.scrollTo(0,0);}
 if(native&&!document.hidden&&route()==='history')void refreshRuntime().catch(reportRuntimeError);
});

render();
if(native){
 const initialSections=['reload-games','reload-clips','reload-global','reload-preferences','reload-replay-preferences'];
 startRuntime({initialize:()=>Promise.all(initialSections.map(name=>reloaders[name]())),refresh:refreshRuntime,render,checkUpdates:checkUpdatesOnStartup,updatePresentation:refreshUpdateCard,startPolling:()=>pollVisibleRuntime(document,refreshRuntime,pollDelay,reportRuntimeError),onError:reportRuntimeError});
}else{
 const connectionStatus=$('#connection-status');
 if(connectionStatus)connectionStatus.textContent='Browser inspection · backend disconnected';
 for(const section of Object.keys(loaded))errors[section]='Open the native app to load your saved data.';
 render();
}

// The visibility observer queues newly exposed previews without a scroll handler.
