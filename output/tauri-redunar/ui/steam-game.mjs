import {icon} from './icons.mjs';
import {copySteamOption} from './steam-setup.mjs';

const escape=value=>String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const pending=(game,state)=>state.pending?.some(c=>c.game===game.id||c.app===game.steam_app_id);
const saved=(game,state)=>new Map(state.saved).get(game.steam_app_id);

export function configured(game,state={}){
 return saved(game,state)===true;
}

export function steamLabel(game,state={}){
 if(pending(game,state))return 'Pending Steam changes';
 if(configured(game,state))return 'Remove Steam integration';
 return saved(game,state)===false?'Set up Steam':'Review Steam options';
}

export function gameSteamPlan(game,state,playing=false){
 const current=saved(game,state),remove=current===true;
 const title=remove?`Remove Steam integration for ${game.name}?`:
  current===false?`Set up ${game.name} in Steam`:`Review Steam options for ${game.name}`;
 const restart=state.running===true;
 const blocked=playing||state.error||pending(game,state)||typeof state.running!=='boolean'||typeof current!=='boolean';
 const when=blocked?null:restart?'restart':'now';
 const automatic=remove?(restart?'Remove and restart Steam':'Remove integration'):
  (restart?'Apply and restart Steam':'Apply to Steam');
 const hint=pending(game,state)?'Review pending changes in Manage Steam integration.':
  current===null?'Keep your existing launch options. Review them before pasting.':
  current===undefined||state.running==null?'Redunar couldn’t verify Steam setup. Check Launch Options in Steam.':
  playing?'End the current session before changing Steam integration.':
  remove?'Your game and settings stay in Redunar.':
  restart?'Paste the launch option yourself to keep Steam open.':'Steam is closed. No restart needed.';
 return {title,remove,when,automatic,hint};
}

function manualInstructions(game,command,remove,modal){
 const hint=remove?'Clear Launch Options only if the entire field matches the command below.':
  'Paste this command only if Launch Options is empty. Keep any existing options.';
 modal(remove?'Remove the launch option':'Paste the launch option',
  `<p>Steam → ${escape(game.name)} → Properties → General → Launch Options</p>
  <p>${hint}</p>
  <div class="steam-options-field"><textarea id="steam-launch-options" aria-label="Redunar launch option" rows="2" readonly spellcheck="false">${escape(command)}</textarea>
  ${remove?'':`<button class="button" type="button" data-copy-command aria-label="Copy launch option" title="Copy launch option">${icon('copy')}</button><span class="refresh-status" role="status" data-steam-copy-status></span>`}</div>
  <div class="dialog-actions"><button class="button" type="button" data-close>Close</button></div>`);
 if(remove)return;
 const field=document.querySelector('#steam-launch-options'),button=document.querySelector('[data-copy-command]');
 const status=document.querySelector('[data-steam-copy-status]');
 let reset;
 button.onclick=async()=>{
  if(button.hasAttribute('aria-busy'))return;
  clearTimeout(reset);
  button.setAttribute('aria-busy','true');
  status.textContent='';
  const copied=await copySteamOption(field,status);
  if(!button.isConnected)return;
  button.removeAttribute('aria-busy');
  button.innerHTML=icon(copied?'check':'warning');
  button.title=status.textContent;
  reset=setTimeout(()=>{button.innerHTML=icon('copy');button.title='Copy launch option';},1800);
 };
 void button.onclick();
}

export async function openGameSteam(game,state,modal,submit,{call,playing=false}={}){
 const {title,remove,when,automatic,hint}=gameSteamPlan(game,state,playing);
 const queued=when==='restart'&&state.pending?.length?'<p>Restarting Steam also applies pending changes.</p>':'';
 const manual=remove?'Remove manually':icon('copy')+' Copy launch option';
 modal(title,`<p>${escape(hint)}</p>${queued}
  ${state.error?`<p role="alert">${escape(state.error)}</p>`:''}
  <p data-steam-unavailable role="status" hidden></p>
  <form id="manage-steam" data-operation="${remove?'remove':'enable'}">
   <div class="dialog-actions">
    <button class="button" type="button" data-steam-manual disabled>${manual}</button>
    ${when?`<button class="button primary" type="submit" disabled>${automatic}</button>`:''}
   </div>
  </form>`);
 const form=document.querySelector('#manage-steam');
 const button=form.querySelector('[data-steam-manual]');
 const apply=form.querySelector('[type=submit]');
 const note=document.querySelector('[data-steam-unavailable]');
 const current=()=>form.isConnected&&!form.closest('dialog:not([open])');
 form.onsubmit=event=>{
  event.preventDefault();
  if(when&&!apply.disabled&&current()&&!form.inert)submit(form,[{game:game.id,app:game.steam_app_id,enable:!remove}],when);
 };
 // Fetch the command before the click so clipboard access keeps user activation.
 try{
  const setup=await call?.('steam_setup_status',{gameId:game.id});
  if(!current())return;
  if(!setup?.available||setup.app_id!==game.steam_app_id||!setup.launch_options){
   throw Error(setup?.available===false?setup.status:'Redunar couldn’t load the launch option.');
  }
  if(apply)apply.disabled=false;
  button.disabled=false;
  button.onclick=()=>{
   if(current()&&!form.inert)manualInstructions(game,setup.launch_options,remove,modal);
  };
 }catch(error){
  if(!current())return;
  note.textContent=error instanceof Error?error.message:String(error);
  note.hidden=false;
 }
}
