import {openGameSteam} from './steam-game.mjs';
export {steamLabel,configured} from './steam-game.mjs';
// Launch text and paths never cross the write boundary. The service verifies
// both IDs again when Steam closes, including after a Redunar restart.
const escape=value=>String(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export const nativeSteam=g=>g.steam_app_id&&(g.native_steam??(g.exe==='/usr/bin/steam'));
const cancel='<button class="button" type="button" data-close>Cancel</button>';
const actions=label=>`<div class="dialog-actions">${cancel}<button class="button primary" type="submit">${label}</button></div>`;

export function scanRows(candidates,games){
 return candidates.map(c=>{
  const steam=c.source==='Steam';
  const existing=games.find(g=>steam?c.source_id!=null&&g.steam_app_id===c.source_id:c.launch_executable&&(g.exe??g.executable)===c.launch_executable);
  const app=steam&&c.launch_executable==='/usr/bin/steam'?c.source_id:null;
  return {value:c.candidate_id,name:c.name,existing,app,steamId:steam?c.source_id:null,disabled:!!existing||!c.importable,
   note:existing?'Already in your library':!c.importable?'Launch unavailable':steam?(app?'Steam':'Flatpak Steam'):'Desktop'};
 });
}

function choices(state){
 const options=state.running===false?[['now','Apply now']]:state.running?[['restart','Restart Steam now'],['closed','When Steam closes']]:[];
 return `<div class="steam-timing" hidden role="group" aria-label="Apply changes">
 <strong>Apply changes</strong>
 <div>${options.map(([id,label])=>`<button type="button" class="button" data-when="${id}">${label}</button>`).join('')}</div>
 ${state.running==null?'<small>Steam status unavailable. Try again later.</small>':''}</div>`;
}
function list(rows,state,scan){
 const names=new Set(),duplicates=new Set();
 for(const row of rows){
  if(names.has(row.name))duplicates.add(row.name);
  names.add(row.name);
 }
 return `<div class="steam-list">
 <label class="discovery-row select-games" hidden><input type="checkbox" data-all>Select all</label>
 <div class="discovery-list">${rows.map((r,i)=>`<label class="discovery-row ${r.disabled?'unavailable':''}">
 <input type="checkbox" name="${scan?'candidateId':'steamGame'}" data-index="${i}" value="${escape(r.value)}" ${r.disabled?'disabled':scan?'checked':''}>
 <strong>${escape(r.name)}${(r.steamId??r.app)&&duplicates.has(r.name)?' · Steam ID '+escape(r.steamId??r.app):''}</strong><small>${escape(r.note)}</small></label>`).join('')||'<p class="empty">No installed games were found.</p>'}</div>
 ${scan?'':choices(state)}</div>`;
}

export function selectionLimit(catalogSize){
 return Math.max(0,Math.min(64,256-catalogSize));
}
function bind(form,rows,state,scan,limit=512){
 const all=form.querySelector('[data-all]'),choices=form.querySelector('.steam-timing');
 const boxes=[...form.querySelectorAll('[data-index]:not(:disabled)')];
 const buttons=[...form.querySelectorAll('[data-when]')];
 const submit=form.querySelector('[type=submit]');
 if(scan)boxes.slice(limit).forEach(box=>{box.checked=false;});
 let when=scan?'skip':state.running===false?'now':state.running?'closed':'skip';
 function read(){
  const selected=boxes.filter(b=>b.checked).map(b=>rows[b.dataset.index]);
  if(scan)return {selected:selected.length<=limit?selected:[],when:'skip'};
  return {selected,when};
 }
 function update(){
  const {selected}=read(),n=selected.length;
  all.checked=n>0&&n===boxes.length;all.disabled=!boxes.length||!limit;all.indeterminate=n>0&&!all.checked;
  if(scan&&boxes.length>limit){
   all.parentElement.childNodes[1].textContent=n?'Clear selection':limit?'Select first '+limit:'Library full';
   all.checked=n>0;all.indeterminate=false;
   for(const box of boxes)box.disabled=n>=limit&&!box.checked;
  }
  all.parentElement.hidden=!boxes.length||(boxes.length===1&&limit>0);
  if(scan){
   submit.disabled=!n;
   submit.textContent='Add games';
   return;
  }
  choices.hidden=!n||form.dataset.operation==='cancel';
  for(const button of buttons)button.setAttribute('aria-pressed',String(button.dataset.when===when));
  submit.disabled=!n||(state.running==null&&form.dataset.operation!=='cancel');
  submit.textContent=form.dataset.operation==='cancel'?'Cancel pending changes':
   when==='restart'?(form.dataset.operation==='remove'?'Remove and restart Steam':'Set up and restart Steam'):
   form.dataset.operation==='remove'?'Remove integration':'Set up Steam';
 }
 all.onchange=()=>{boxes.forEach((box,i)=>{box.checked=all.checked&&i<limit;});update();};
 for(const box of boxes)box.onchange=update;
 for(const button of buttons)button.onclick=()=>{when=button.dataset.when;update();};
 update();return {read,update};
}

export function scanContent(candidates,games,state={}){
 const rows=scanRows(candidates,games).filter(row=>!row.disabled);
 const limit=selectionLimit(games.length);
 if(!limit||!rows.length){
  const title=!limit?'Library full':candidates.length?'No new games':'No games found';
  const hint=!limit?'Remove a game from your library before adding another.':
   !candidates.length?'Choose a program to add a game manually.':
   candidates.some(c=>!c.importable)?'No new games have an available launcher.':'All available games are in your library.';
  const add=limit?'<button type="button" class="button primary" data-action="add-game">Add manually</button>':'';
  return {title,rows:[],html:`<p>${hint}</p><div class="dialog-actions"><button type="button" class="button" data-close>Close</button>${add}</div>`};
 }
 const saved=new Map(state.saved);
 for(const row of rows){
  if(row.app&&saved.get(row.app)===true)row.note='Steam · Configured';
 }
 const single=rows.length===1;
 const title=single?`Add ${rows[0].name} to your library?`:'Add games to your library';
 const hint=rows[0].app?(saved.get(rows[0].app)===true?'Steam integration is already set up.':'Found in Steam. Launch options stay unchanged.'):
  rows[0].steamId?'Found in Flatpak Steam. Steam integration requires the native Steam client.':'Found a desktop entry for this game.';
 const html=`${single?'<p>'+hint+'</p>':''}<form id="discovery-form">${single?'':list(rows,state,true)}
 ${actions(single?'Add game':'Add games')}</form>`;
 return {title,rows,html};
}
export function showScan(candidates,games,state,modal){
 const {title,rows,html}=scanContent(candidates,games,state);
 modal(title,html);
 if(!rows.length)return;
 const form=document.querySelector('#discovery-form');
 if(rows.length===1){
  const submit=form.querySelector('[type=submit]');
  form.selection={
   read:()=>({selected:rows,when:'skip'}),
   update(){submit.disabled=false;submit.textContent='Add game';}
  };
 }else form.selection=bind(form,rows,state,true,selectionLimit(games.length));
}

export function importedChanges(selected,games){
 return selected.filter(r=>r.app).map(({app})=>{
  const matches=games.filter(g=>g.steam_app_id===app&&nativeSteam(g));
  if(matches.length!==1)throw Error('Check the imported games in Manage Steam integration.');
  return {game:matches[0].id,app,enable:true};
 });
}

// The catalog now includes the imported IDs. Leave custom commands and
// already configured games out of the transaction before requesting a restart.
export function setupPlan(changes,state){
 const saved=new Map(state.saved);
 const eligible=[],custom=[];
 for(const change of changes){
  const current=saved.get(change.app);
  if(current===undefined)throw Error(state.error||'Steam setup is unavailable.');
  if(current===false)eligible.push(change);
  if(current===null)custom.push(change);
 }
 return {eligible,custom};
}

export function needsSteamSetup(g,state){
 // The running state controls restart availability. A queue error can belong to another game.
 return !!g&&!!nativeSteam(g)&&
  !state.pending.some(change=>change.app===g.steam_app_id||change.game===g.id&&g.id!=null)&&
  new Map(state.saved).get(g.steam_app_id)===false;
}

export async function steamState(call){
 try{return await call('steam_integration_state');}
 catch(error){return {running:null,pending:[],error:String(error)};}
}

export function manageSteam(games,state,modal,submit,only=null,options={}){
 const eligible=games.filter(g=>nativeSteam(g)&&(!only||g.id===only));
 // A reimport can give a pending app a new catalog ID. Cancel with the
 // original queued identity even when that profile no longer exists.
 const pending=state.pending.filter(c=>!only||c.game===only||eligible.some(g=>g.steam_app_id===c.app));
 if(only&&!pending.length&&eligible.length===1){
  return openGameSteam(eligible[0],state,modal,submit,options);
 }
 const free=eligible.filter(g=>!pending.some(c=>c.game===g.id||c.app===g.steam_app_id));
 const saved=new Map(state.saved);
 const modes=[];
 if(free.some(g=>saved.get(g.steam_app_id)===false))modes.push(['enable','Set up']);
 if(free.some(g=>saved.get(g.steam_app_id)===true))modes.push(['remove','Remove']);
 if(pending.length)modes.push(['cancel','Pending changes']);
 function open(operation){
  const cancelling=operation==='cancel';
  const rows=cancelling?pending.map(c=>({name:eligible.find(g=>g.steam_app_id===c.app)?.name||'Steam App ID '+c.app+' (removed)',app:c.app,value:c.game,enable:c.enable,note:c.enable?'Setup pending':'Removal pending'})):
   free.map(g=>{
    const current=saved.get(g.steam_app_id),enable=operation==='enable';
    const note=current===true?'Configured':current===false?'Not configured':current===null?'Custom options':'Unavailable';
    return {name:g.name,value:g.id,app:g.steam_app_id,enable,note,disabled:operation==='view'||current!==(enable?false:true)};
   });
  const actionable=rows.some(row=>!row.disabled);
  modal(only?'Steam integration':'Manage Steam integration',`<form id="manage-steam" data-operation="${operation}">
   ${modes.length>1?`<div class="steam-modes">${modes.map(([mode,label])=>`<button type="button" class="button" data-mode="${mode}" aria-pressed="${operation===mode}">${label}</button>`).join('')}</div>`:''}
   ${operation==='remove'?'<p class="small-note">Removing integration clears Redunar’s Steam launch options. Games and settings stay in your library.</p>':''}
   ${state.error?`<p role="alert">${escape(state.error)}</p>`:''}
   ${rows.length?list(rows,state,false):`<p class="empty">${cancelling?'No pending changes.':'No native Steam games available.'}</p>`}
   ${actionable?actions('Apply'):'<div class="dialog-actions"><button type="button" class="button" data-close>Done</button></div>'}</form>`);
  const form=document.querySelector('#manage-steam');
  for(const button of form.querySelectorAll('[data-mode]'))button.onclick=()=>open(button.dataset.mode);
  if(!actionable)return;
  const selection=bind(form,rows,state,false);
  if(only&&rows.length===1)form.querySelector('[data-all]').click();
  form.onsubmit=event=>{
   event.preventDefault();
   const {selected,when}=selection.read();
   if(selected.length&&!form.inert&&(cancelling||when!=='skip'))submit(form,selected.map(r=>({game:r.value,app:r.app,enable:r.enable})),cancelling?'cancel':when);
  };
 }
 open(modes[0]?.[0]??'view');
}
