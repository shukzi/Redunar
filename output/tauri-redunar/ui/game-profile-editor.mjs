import {setGameDraftField, setGameDraftLayout} from './game-drafts.mjs';
import {draftFieldChanged} from './native-data.mjs';
import {effectiveMetrics} from './overlay-metrics.mjs';
import {updatePrecisionSliders} from './precision-sliders.js';
import {enhancePrecisionSelects} from './precision-selects.js';

export const saveDurations=[15,30,60,120,180,300,600,900];
export const gameSettingGroups={
 overlay:['overlay','captureMetrics','preset','metrics','layout','palette','branding','position','edgeSpacing','scale','opacity'],
 replay:['fps','quality','initialDuration','microphone','microphoneGain'],
 shortcuts:saveDurations.map(seconds=>`save${seconds}`),
};
const tabs=[['overlay','Overlay'],['metrics','Metrics'],['replay','Instant Replay'],['shortcuts','Shortcuts']];
const owns=(object,key)=>Object.hasOwn(object||{},key);

export function markTabChanges(tab,dirty){
 tab.toggleAttribute('data-unsaved',dirty);
 const label=tab.textContent.trim()+(dirty?', unsaved changes':'');
 if(tab.getAttribute('aria-label')!==label)tab.setAttribute('aria-label',label);
}

export function splitOverlay(template,selected){
   const find=selector=>template.content.querySelector(selector);
   const metrics=selected==='metrics';
   const panel=find(metrics?'.overlay-information':'.overlay-style');
   find(metrics?'.overlay-style':'.overlay-information').remove();
   panel.removeAttribute('data-editor-inactive');
   panel.removeAttribute('inert');
   panel.removeAttribute('aria-labelledby');
   panel.setAttribute('aria-hidden','false');
   panel.setAttribute('role','group');
   panel.setAttribute('aria-label',metrics?'Metrics':'Overlay appearance');
   const title=document.createElement('h2');
   title.textContent=metrics?'Session metrics':'Overlay appearance';
   find('.overlay-editor-tabs').replaceWith(title);
   const toggle=find(metrics?'.session-metrics-panel':'.live-overlay-panel');
   find('.overlay-runtime-section').remove();
   panel.prepend(toggle);
   const right=find('.overlay-settings-panel');
   right.insertAdjacentHTML('afterbegin','<div class="overlay-preview-heading"><h2>Overlay preview</h2></div>');
   return right;
}
export function createGameProfileEditor({settingsContext,game,globalValues,preferences,shortcuts,baselines,renderContent,draw,refresh,changed,locked,session}) {
 let tab='overlay',selected=tab;
 const previousPanelPresets=new Map();
 const seededMetrics=new Map();
 function inheritedValues(){
  const prefs=preferences()||{};
  return {...globalValues(),initialDuration:prefs.initial_save_duration_seconds||30,microphone:prefs.microphone_mode!=='off',microphoneGain:prefs.microphone_gain_db??0,...Object.fromEntries(saveDurations.map((seconds,index)=>[`save${seconds}`,shortcuts()[index+1]||'']))};
 }
 function effective(){
  const values={...inheritedValues(),...game()?.overrides},prefs={...preferences()};
  prefs.initial_save_duration_seconds=values.initialDuration;
  prefs.microphone_gain_db=values.microphoneGain;
  prefs.microphone_mode=values.microphone?(prefs.microphone_mode==='off'?'default':prefs.microphone_mode):'off';
  return {values,preferences:prefs,shortcuts:[shortcuts()[0]||'',...saveDurations.map(seconds=>values[`save${seconds}`]||'')]};
 }
 function customized(key){return owns(game()?.overrides,key);}
 function editable(scope=tab){return Boolean(game())&&!locked(scope);}
 function dirty(scope){
  const keys=scope==='metrics'?['captureMetrics','preset','metrics']:scope==='overlay'?gameSettingGroups.overlay.filter(k=>!['captureMetrics','preset','metrics'].includes(k)):gameSettingGroups[scope];
  const current=game()?.overrides,saved=baselines().get(game()?.id);
  const inherited=inheritedValues().preset;
  const fpsChange=((current?.preset??inherited)==='FPS only')!==((saved?.preset??inherited)==='FPS only');
  if(fpsChange&&scope==='overlay')return true;
  if(fpsChange&&scope==='metrics')return keys.some(key=>key!=='preset'&&(owns(current,key)!==owns(saved,key)||draftFieldChanged(current,saved,key)));
  return keys.some(key=>owns(current,key)!==owns(saved,key)||draftFieldChanged(current,saved,key));
 }
 function keyFor(control){
  if(control.dataset.gameField)return control.dataset.gameField;
  if(control.dataset.gamePreference)return control.dataset.gamePreference==='initial-duration'?'initialDuration':'microphone';
  if(control.dataset.gameShortcut!==undefined)return `save${saveDurations[Number(control.dataset.gameShortcut)-1]}`;
  if(control.hasAttribute('data-game-metric'))return 'metrics';
  if(control.id==='microphone-gain')return 'microphoneGain';
  return ['preset','layout','palette'].find(key=>control.hasAttribute(`data-game-${key}`))||null;
 }
 function panel(g,detection){
  if(detection)return settingsContext('match',detection);
  if(tab==='replay'&&!preferences())return '<p role="status">Recording preferences unavailable. <button class="button" data-action="reload-replay-preferences">Retry</button></p>';
  const canEdit=editable(),state=effective();
  const template=document.createElement('template');
  template.innerHTML=renderContent(tab,state);
  function addWarning(container,key){
   const note=document.createElement('span');
   note.className='feature-warning';
   note.dataset.gameAvailability=key;
   note.textContent='Unavailable on this computer.';
   note.hidden=true;
   container.append(note);
  }
  if(tab==='replay'){
   template.content.querySelector('h2').textContent='Capture settings';
   addWarning(template.content.querySelector('[data-replay-mode]').previousElementSibling,'instant_replay');
  }
  if(tab==='overlay'){
   template.content.querySelector('.overlay-visibility-description').textContent='Save changes to show or hide the overlay for this game.';
   addWarning(template.content.querySelector('.live-overlay-panel .overlay-field-row > div'),'in_game_overlay');
   addWarning(template.content.querySelector('.session-metrics-panel .overlay-field-row > div'),'frame_metrics');
  }
  if(tab==='overlay')splitOverlay(template,selected);
  // Only form controls dispatch edits. The HUD uses its layout attributes for styling.
  const fields={global:'field','replay-preference':'preference',preset:'preset',layout:'layout',palette:'palette',metric:'metric',shortcut:'shortcut',action:'action'};
  for(const control of template.content.querySelectorAll('button,input,select')){
   for(const [shared,profile] of Object.entries(fields)){
    const name=`data-${shared}`;
    if(!control.hasAttribute(name))continue;
    control.setAttribute(`data-game-${profile}`,control.getAttribute(name));
    control.removeAttribute(name);
   }
  }
  for(const selector of ['[data-game-field="format"]','[data-game-preference="outside"]'])template.content.querySelector(selector)?.closest('.field').remove();
  template.content.querySelector('.path-value')?.closest('.field').remove();
  template.content.querySelector('.replay-pref-actions')?.remove();
  template.content.querySelector('.microphone-device')?.remove();
  template.content.querySelectorAll('.auto-saved-label').forEach(element=>element.remove());
  if(tab==='shortcuts'){
   template.content.querySelector('[data-game-shortcut="0"]')?.closest('.field').remove();
   template.content.querySelector('.section-heading p').textContent='Save shortcuts apply while this game is active. The replay-menu shortcut is set in Global settings.';
   const badge=template.content.querySelector('[data-shortcut-status]');
   if(badge&&String(session()?.game_id)!==String(g.id))badge.remove();
  }
  if(!canEdit)for(const control of template.content.querySelectorAll('input,select,button'))if(!control.hasAttribute('data-overlay-editor-tab'))control.disabled=true;
  return settingsContext(tab,template.innerHTML);
 }
 function markup(g,detection){
  return `<div class="detail-body game-profile-editor" id="game-profile-editor"><div class="tabbar profile-tabs" role="tablist" aria-label="Game profile settings">${tabs.map(([key,label])=>`<button role="tab" data-game-settings-tab="${key}" aria-selected="${!detection&&selected===key}" class="${!detection&&selected===key?'active':''}">${label}</button>`).join('')}<button role="tab" data-library-tab="match" aria-selected="${!!detection}" class="${detection?'active':''}">Game detection</button></div><div class="profile-shared-controls">${panel(g,detection)}</div></div>`;
 }
 function update(modules){
  const root=document.querySelector('#game-profile-editor');if(!root)return;
  updateTabLabels(root);
  for(const note of root.querySelectorAll('[data-game-availability]')){
   const state=modules?.[note.dataset.gameAvailability];
   const unavailable=Boolean(state?.startsWith('Unavailable')||state?.startsWith('PlannedUnavailable'));
   if(note.hidden===unavailable)note.hidden=!unavailable;
  }
  const canEdit=editable(),values=effective().values;
  for(const control of root.querySelectorAll('[data-game-field],[data-game-preference],[data-game-shortcut],[data-game-action],[data-game-preset],[data-game-layout],[data-game-palette],[data-game-metric]')){
   if(control.closest('.microphone-controls'))continue;
   const metric=control.hasAttribute('data-game-metric'),preset=control.hasAttribute('data-game-preset');
   const disabled=!canEdit||(metric&&values.preset!=='Custom')||((preset||control.dataset.gameField==='branding')&&values.preset==='FPS only');
   if(control.disabled!==disabled)control.disabled=disabled;
  }
  for(const reset of root.querySelectorAll('[data-inherit]'))reset.disabled=!canEdit;
  enhancePrecisionSelects(root);
  updatePrecisionSliders(root);
 }
 function inheritance(root){
  const values=effective().values;
  const inherited=inheritedValues();
  function describe(reset){
   const key=reset.dataset.inherit,value=inherited[key];
   const unit={edgeSpacing:' px',scale:'%',opacity:'%',microphoneGain:' dB',initialDuration:' s'}[key]||'';
   const display=typeof value==='boolean'?(value?'On':'Off'):Array.isArray(value)?value.join(', '):value;
   const name=reset.dataset.setting;
   reset.title='Use global '+name+(display==null?'':' · '+(display===''?'Unassigned':display+unit));
   reset.setAttribute('aria-label','Reset '+name+' to global setting');
  }
  const keys=new Set(Object.keys(game().overrides));
  if(keys.has('preset')&&(values.preset==='FPS only'||inheritedValues().preset==='FPS only'))keys.add('layout');
  for(const node of root.querySelectorAll('[data-inherit]')){
   describe(node);
   node.hidden=!keys.has(node.dataset.inherit);
   node.disabled=!editable();
  }
  for(const control of root.querySelectorAll('[data-game-field],[data-game-preference],[data-game-shortcut],[data-game-layout],[data-game-palette],[data-game-preset],#microphone-gain')){
   const key=keyFor(control);
   if(!key||root.querySelector('[data-inherit="'+key+'"]'))continue;
   const row=control.closest('.field,.overlay-setting-row,.overlay-field-row,.microphone-controls');
   const label=row?.querySelector('h3,label,.microphone-gain-label');
   if(!label)continue;
   addReset(label,key);
  }
  if(!root.querySelector('[data-inherit="metrics"]'))addReset(root.querySelector('.metrics-title'),'metrics');
  function addReset(label,key){
   if(!label)return;
   const reset=document.createElement('button');
   reset.type='button';reset.dataset.inherit=key;
   reset.hidden=!keys.has(key);
   reset.dataset.setting=label.textContent.trim().toLowerCase();
   describe(reset);
   reset.innerHTML='Reset <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M3 4v6h6M3 10a9 9 0 1 1 2 8"/></svg>';
   reset.disabled=!editable();
   label.after(reset);
  }
 }
 function feedback(){
  changed();
  const root=document.querySelector('#game-profile-editor');if(!root)return;
  inheritance(root);
  const values=effective().values,invalid=values.preset==='Custom'&&!values.metrics?.length;
  const validation=root.querySelector('#metric-validation');if(validation)validation.textContent=invalid?'Select at least one metric to save a Custom layout.':'';
  const save=document.querySelector('[data-action="save-game"]');if(save&&invalid)save.disabled=true;
  updateTabLabels(root);
 }
 function updateTabLabels(root){
  for(const button of root.querySelectorAll('[data-game-settings-tab]')){
   markTabChanges(button,dirty(button.dataset.gameSettingsTab));
  }
 }
 function redraw(){draw(effective());feedback();}
 function set(key,value){if(!game())return;setGameDraftField(game().overrides,baselines().get(game().id),inheritedValues(),key,value);feedback();}
 function leaveCustomMetrics(){
  const {id,overrides}=game(),saved=baselines().get(id);
  const seed=seededMetrics.get(id);
  if(seed&&saved?.preset!=='Custom'&&!draftFieldChanged(effective().values,{metrics:seed},'metrics'))delete overrides.metrics;
  else if(overrides.metrics?.length===0){
   if(owns(saved,'metrics'))overrides.metrics=[...saved.metrics];
   else delete overrides.metrics;
  }
  seededMetrics.delete(id);
 }
 function discard(id){previousPanelPresets.delete(id);seededMetrics.delete(id);}
 document.addEventListener('click',event=>{
  const target=event.target.closest('button,input,select');if(!target?.closest('#game-profile-editor'))return;
  if(target.dataset.inherit){
   event.preventDefault();event.stopImmediatePropagation();
   if(!editable())return;
   const key=target.dataset.inherit,g=game(),values=effective().values;
   delete g.overrides[key];
   if(key==='layout'){
    if(inheritedValues().preset==='FPS only')delete g.overrides.preset;
    else if(values.preset==='FPS only'){
     const previous=previousPanelPresets.get(g.id);
     if(previous&&previous!=='FPS only')g.overrides.preset=previous;
     else delete g.overrides.preset;
    }
   }
   if(key==='preset'||key==='layout')previousPanelPresets.delete(g.id);
   // A saved Custom preset has no temporary seed. Restore its saved
   // selection too if the draft briefly had no metrics checked.
   if(key==='preset'||(key==='layout'&&values.preset!==effective().values.preset))leaveCustomMetrics();
   if(key==='metrics')seededMetrics.delete(g.id);
   refresh();
   document.querySelector('#game-profile-editor .profile-tabs .active')?.focus({preventScroll:true});
   return;
  }
  if(target.dataset.gameSettingsTab){event.preventDefault();event.stopImmediatePropagation();if(target.classList.contains('active'))return;selected=target.dataset.gameSettingsTab;tab=selected==='metrics'?'overlay':selected;refresh();return;}
  const action=target.dataset.gameAction;
  const choice=['preset','layout','palette'].find(name=>target.hasAttribute(`data-game-${name}`));
  if(!action&&!choice)return;
  event.preventDefault();event.stopImmediatePropagation();
  if(!editable())return;
  if(action==='clear-shortcuts')for(const name of gameSettingGroups.shortcuts)game().overrides[name]='';
  else if(choice==='layout'){
   const {id,overrides}=game();
   if(target.dataset.gameLayout==='FPS only'&&overrides.metrics?.length===0)leaveCustomMetrics();
   const remembered=setGameDraftLayout(overrides,baselines().get(id),inheritedValues(),target.dataset.gameLayout,previousPanelPresets.get(id));
   previousPanelPresets.set(id,remembered);
  }else if(choice==='preset'){
   const before=effective().values;if(target.dataset.gamePreset===before.preset)return;
   if(before.preset==='Custom')leaveCustomMetrics();
   const {id}=game(),savedPreset=baselines().get(id)?.preset??inheritedValues().preset;
   if(target.dataset.gamePreset==='Custom'&&savedPreset!=='Custom'&&!customized('metrics')){
    const metrics=effectiveMetrics(before.preset,before.metrics);
    seededMetrics.set(id,metrics);set('metrics',metrics);
   }
   set('preset',target.dataset.gamePreset);
  }else if(choice==='palette'){if(effective().values.palette===target.dataset.gamePalette)return;set('palette',target.dataset.gamePalette);}
  else return;
  refresh();
 },true);
 function input(event){
  const control=event.target;if(!control.closest('#game-profile-editor')||!editable())return;
  if(control.hasAttribute('data-game-metric')){
   const values=effective().values;if(values.preset!=='Custom')return;
   set('metrics',control.checked?[...new Set([...values.metrics,control.dataset.gameMetric])]:values.metrics.filter(metric=>metric!==control.dataset.gameMetric));redraw();return;
  }
  const key=keyFor(control);if(!key)return;
  if(control.dataset.gameShortcut!==undefined){set(key,control.value);return;}
  if(!control.hasAttribute('data-game-field')&&!control.hasAttribute('data-game-preference')&&control.id!=='microphone-gain')return;
  const value=control.type==='checkbox'?control.checked:['fps','edgeSpacing','scale','opacity','initialDuration','microphoneGain'].includes(key)?Number(control.value):control.value;
  set(key,value);if(tab==='overlay')redraw();
  if(event.type==='change'&&control.type!=='range')refresh();
 }
 document.addEventListener('input',input,true);document.addEventListener('change',input,true);
 function canReset(){
  const current=game();
  if(!current||!editable('overlay')||!Object.keys(current.overrides).length)return false;
  // A reset may drop unsaved edits, but cannot clear saved session-locked fields.
  const saved=baselines().get(current.id);
  return ['replay','shortcuts'].every(scope=>editable(scope)||!gameSettingGroups[scope].some(key=>owns(saved,key)));
 }
 function valid(){const values=effective().values;return values.preset!=='Custom'||Boolean(values.metrics?.length);}
 function validate(){
  const values=effective().values;if(values.preset==='Custom'&&!values.metrics?.length)throw Error('Select at least one metric to save a Custom layout.');
  const bindings=effective().shortcuts.filter(Boolean).map(value=>value.replaceAll(' ','').toLowerCase());
  if(new Set(bindings).size!==bindings.length)throw Error('Use a different shortcut for each action.');
 }
 return {markup,panel,selectedTab:()=>selected,effective,editable,canReset,discard,saved:id=>seededMetrics.delete(id),tab:()=>tab,redraw,feedback,update,set,valid,validate};
}
