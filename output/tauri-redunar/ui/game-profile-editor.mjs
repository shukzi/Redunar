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
const tabs=[['overlay','Overlay & metrics'],['replay','Instant replay'],['shortcuts','Keyboard shortcuts']];
const owns=(object,key)=>Object.hasOwn(object||{},key);

export function createGameProfileEditor({game,globalValues,preferences,shortcuts,baselines,renderContent,draw,refresh,changed,locked,session}) {
 let tab='overlay';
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
  const current=game()?.overrides,saved=baselines().get(game()?.id);
  return gameSettingGroups[scope].some(key=>owns(current,key)!==owns(saved,key)||draftFieldChanged(current,saved,key));
 }
 function keyFor(control){
  if(control.dataset.gameField)return control.dataset.gameField;
  if(control.dataset.gamePreference)return control.dataset.gamePreference==='initial-duration'?'initialDuration':'microphone';
  if(control.dataset.gameShortcut!==undefined)return `save${saveDurations[Number(control.dataset.gameShortcut)-1]}`;
  if(control.hasAttribute('data-game-metric'))return 'metrics';
  if(control.id==='microphone-gain')return 'microphoneGain';
  return ['preset','layout','palette'].find(key=>control.hasAttribute(`data-game-${key}`))||null;
 }
 function markup(g){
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
   if(badge&&String(session()?.game_id)!==String(g.id)){badge.removeAttribute('data-shortcut-status');badge.className='pill';badge.textContent='Next launch';}
  }
  if(!canEdit)for(const control of template.content.querySelectorAll('input,select,button'))if(!control.hasAttribute('data-overlay-editor-tab'))control.disabled=true;
  return `<div class="detail-body game-profile-editor" id="game-profile-editor"><div class="tabbar profile-tabs" role="tablist" aria-label="Game profile settings">${tabs.map(([key,label])=>`<button role="tab" data-game-settings-tab="${key}" aria-selected="${tab===key}" class="${tab===key?'active':''}">${label}${dirty(key)?' <span class="profile-dirty-dot" aria-label="Unsaved changes">●</span>':''}</button>`).join('')}</div><div class="profile-shared-controls">${tab==='replay'&&!preferences()?'<p role="status">Recording preferences unavailable. <button class="button" data-action="reload-replay-preferences">Retry</button></p>':template.innerHTML}</div></div>`;
 }
 function update(modules){
  const root=document.querySelector('#game-profile-editor');if(!root)return;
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
  enhancePrecisionSelects(root);
  updatePrecisionSliders(root);
 }
 function feedback(){
  changed();
  const root=document.querySelector('#game-profile-editor');if(!root)return;
  const values=effective().values,invalid=values.preset==='Custom'&&!values.metrics?.length;
  const validation=root.querySelector('#metric-validation');if(validation)validation.textContent=invalid?'Select at least one metric to save a Custom layout.':'';
  const save=document.querySelector('[data-action="save-game"]');if(save&&invalid)save.disabled=true;
  for(const button of root.querySelectorAll('[data-game-settings-tab]')){
   const marker=button.querySelector('.profile-dirty-dot'),pending=dirty(button.dataset.gameSettingsTab);
   if(!pending)marker?.remove();else if(!marker)button.insertAdjacentHTML('beforeend',' <span class="profile-dirty-dot" aria-label="Unsaved changes">●</span>');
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
  if(target.dataset.gameSettingsTab){event.preventDefault();event.stopImmediatePropagation();tab=target.dataset.gameSettingsTab;refresh();return;}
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
 document.addEventListener('keydown',event=>{
  const control=event.target.closest('[data-game-shortcut]');if(!control||!editable('shortcuts'))return;
  if(['Tab','Control','Alt','Shift','Meta'].includes(event.key))return;
  event.preventDefault();event.stopImmediatePropagation();
  const keyMap={' ':'Space','ArrowUp':'Up','ArrowDown':'Down','ArrowLeft':'Left','ArrowRight':'Right'};
  const value=event.key==='Escape'?'':[event.ctrlKey?'Ctrl':null,event.altKey?'Alt':null,event.shiftKey?'Shift':null,event.metaKey?'Super':null,keyMap[event.key]||(event.key.length===1?event.key.toUpperCase():event.key)].filter(Boolean).join('+');
  control.value=value;set(keyFor(control),value);
 },true);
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
 return {markup,effective,editable,canReset,discard,saved:id=>seededMetrics.delete(id),tab:()=>tab,redraw,feedback,update,set,valid,validate};
}
