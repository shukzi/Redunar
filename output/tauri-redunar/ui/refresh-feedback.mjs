import {icon} from './icons.mjs';

const labels={
  catalog:{ready:'Refresh library',pending:'Refreshing library…',success:'Library refreshed',error:'Library refresh failed'},
  clips:{ready:'Refresh clips',pending:'Refreshing clips…',success:'Clips refreshed',error:'Clip refresh failed'},
  updates:{ready:'Check for updates',pending:'Checking for updates…',success:'Check complete',error:'Update check failed'},
  history:{ready:'Refresh history',pending:'Refreshing history…',success:'History refreshed',error:'History refresh failed'},
  inputs:{ready:'Refresh inputs',pending:'Refreshing…',success:'Inputs refreshed',error:'Input refresh failed'},
  diagnostics:{ready:'Refresh',pending:'Refreshing diagnostics…',success:'Diagnostics refreshed',error:'Diagnostics refresh failed'},
};
export function refreshButtonContent(key) {
  return `<span class="refresh-symbol" data-refresh-symbol aria-hidden="true">${icon('refresh')}</span><span class="refresh-label">${labels[key].ready}</span><span class="refresh-status" aria-live="polite" aria-atomic="true"></span>`;
}

// Feedback follows the read, not a click timer. Short reads remain perceptible;
// repeated requests and stale timer completions cannot overwrite a newer read.
export function createRefreshFeedback({changed=()=>{},now=()=>performance.now(),schedule=setTimeout,unschedule=clearTimeout}={}) {
  const states=new Map();
  function sync(root=document) {
    for(const button of root.querySelectorAll('[data-refresh-key]')){
      const key=button.dataset.refreshKey,phase=states.get(key)?.phase||'ready';
      if(!labels[key]||button.dataset.refreshState===phase)continue;
      const previous=button.dataset.refreshState;
      button.dataset.refreshState=phase;
      const text=labels[key][phase];
      button.setAttribute('aria-label',labels[key].ready);
      if(phase==='pending')button.setAttribute('aria-busy','true');else button.removeAttribute('aria-busy');
      if(phase==='error'||previous==='error'){
        button.querySelector('[data-refresh-symbol]').innerHTML=icon(phase==='error'?'warning':'refresh');
      }
      if(phase==='pending'&&previous==='success'){
        for(const animation of button.querySelector('.refresh-symbol .icon')?.getAnimations?.()||[])animation.currentTime=0;
      }
      const state=states.get(key);
      // A catalog read can replace the button. Resume the same turn after remount.
      if(phase==='pending'||phase==='success'&&previous!=='pending')button.style.setProperty('--refresh-elapsed',(now()-state.started)+'ms');
      button.querySelector('.refresh-status').textContent=phase==='ready'?'':text;
    }
  }
  async function run(key,read,{settled=()=>{}}={}) {
    if(states.get(key)?.phase==='pending')return false;
    const previous=states.get(key);if(previous)unschedule(previous.timer);
    const started=now(),state={phase:'pending',timer:null,started};states.set(key,state);changed();
    const finish=phase=>{
      if(states.get(key)!==state)return;
      state.phase=phase;changed();settled(phase);
      state.timer=schedule(()=>{if(states.get(key)!==state)return;states.delete(key);changed();},1600);
    };
    try{const success=await read();finish(success===false?'error':'success');return success;}
    catch(error){finish('error');throw error;}
  }
  function clear(){for(const state of states.values())unschedule(state.timer);states.clear();}
  return {run,sync,pending:key=>states.get(key)?.phase==='pending',clear};
}
