import test from 'node:test';
import assert from 'node:assert/strict';
import {gameSteamPlan} from '../ui/steam-game.mjs';
import {manageSteam,steamLabel,configured} from '../ui/steam-integration.mjs';
import {copySteamOption} from '../ui/steam-setup.mjs';

const game={id:'1',name:'Game',steam_app_id:42,native_steam:true};
const state={running:true,pending:[],saved:[[42,false]]};

test('setup and removal distinguish an explicit restart from applying while closed',()=>{
 for(const running of [true,false]){
  for(const remove of [true,false]){
   const snapshot={...state,running,saved:[[42,remove]]};
   const plan=gameSteamPlan(game,snapshot);
   assert.equal(plan.when,running?'restart':'now');
   assert.equal(plan.remove,remove);
   assert.equal(configured(game,snapshot),remove);
   assert.equal(steamLabel(game,snapshot),remove?'Remove Steam integration':'Set up Steam');
   assert.equal(plan.automatic.includes('restart'),running);
  }
 }
});

test('custom, unknown, pending and active sessions cannot offer automatic edits',()=>{
 for(const change of [{running:null},{saved:[]},{saved:[[42,null]]},{pending:[{game:'1',app:42}]},{error:'Unavailable'}]){
  assert.equal(gameSteamPlan(game,{...state,...change}).when,null);
 }
 assert.equal(gameSteamPlan(game,state,true).when,null);
 assert.equal(steamLabel(game,{...state,saved:[[42,null]]}),'Review Steam options');
});

function dialog(t){
 const apply={disabled:true},button={disabled:true},note={hidden:true};
 const form={isConnected:true,closest:()=>null,querySelector:selector=>selector.includes("submit")?apply:button};
 const previous=globalThis.document;
 globalThis.document={querySelector:selector=>selector==='#manage-steam'?form:note};
 t.after(()=>{globalThis.document=previous;});
 return {button,note,form,apply};
}

test('per-game edits submit only the saved identity, operation and timing',async t=>{
 const {button,form}=dialog(t);
 const calls=[],edits=[];
 const call=async(...args)=>{
  calls.push(args);
  return {available:true,app_id:42,launch_options:'command'};
 };
 const submit=(target,...args)=>{edits.push(args);target.inert=true;};
 await manageSteam([game],state,()=>{},submit,game.id,{call});
 assert.deepEqual(calls,[['steam_setup_status',{gameId:'1'}]]);
 assert.equal(button.disabled,false);
 assert.equal(edits.length,0);
 for(let i=0;i<2;i++)form.onsubmit({preventDefault(){}});
 assert.deepEqual(edits,[[[{game:'1',app:42,enable:true}],'restart']]);
});

test('mismatched and detached responses never enable manual copy',async t=>{
 const {button,form,note,apply}=dialog(t);
 const call=async()=>({available:true,app_id:43,launch_options:'command'});
 await manageSteam([game],state,()=>{},assert.fail,game.id,{call});
 assert.ok(button.disabled&&apply.disabled&&!note.hidden);
 form.onsubmit({preventDefault(){}});
 const request=manageSteam([game],state,()=>{},assert.fail,game.id,{call:async()=>({...await call(),app_id:42})});
 form.isConnected=false;
 await request;
 assert.ok(button.disabled);
});

test('a clipboard failure leaves the command selected for manual copy',async()=>{
 const status={};
 let selected=false;
 const field={isConnected:true,closest:()=>null,select(){selected=true;},ownerDocument:{execCommand:()=>false}};
 await copySteamOption(field,status);
 assert.match(status.textContent,/manually/);
 assert.ok(selected);
});

test('pending recovery cancels with the queued identity after a reimport',t=>{
 const queued={app:42,game:'9',enable:true};
 const all={parentElement:{},click(){this.checked=true;this.onchange();}};
 const box={dataset:{index:0}},submit={},timing={};
 const form={
  dataset:{operation:'cancel'},
  querySelector:selector=>selector==='[data-all]'?all:selector==='.steam-timing'?timing:submit,
  querySelectorAll:selector=>selector.includes('data-index')?[box]:[]
 };
 const previous=globalThis.document;
 globalThis.document={querySelector:()=>form};
 t.after(()=>{globalThis.document=previous;});
 const edits=[];
 manageSteam([game],{running:null,pending:[queued],error:'Failed'},()=>{},(_,changes,when)=>edits.push({changes,when}),game.id);
 assert.ok(timing.hidden&&!submit.disabled);
 form.onsubmit({preventDefault(){}});
 assert.deepEqual(edits,[{changes:[queued],when:'cancel'}]);
});
