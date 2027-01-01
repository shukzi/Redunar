import {test} from 'node:test';
import assert from 'node:assert/strict';
import {needsSteamSetup,scanContent,importedChanges,scanRows,showScan} from '../ui/steam-integration.mjs';
function renderDiscovery(games,candidates){
 return scanContent(candidates,games,{running:true}).html;
}
function candidate(source,source_id,launch_executable){
 return {candidate_id:'candidate',name:'Discovered game',source,source_id,launch_executable,install_directory:'/games/example',importable:Boolean(launch_executable)};
}
function assertSelectable(html,selectable){
 assert.equal(html.includes('type="submit"'),selectable);
 assert.doesNotMatch(html,/data-when|steam-timing/);
}

test('unimported Steam games remain selectable when another game shares their launcher',()=>{
 for(const executable of ['/usr/bin/steam','/usr/bin/flatpak']){
  const games=[{steam_app_id:949230,executable}]; // Cities: Skylines II
  for(const appId of [645630,960090,1273400]){
   const html=renderDiscovery(games,[candidate('Steam',appId,executable)]);
   assertSelectable(html,true);
   assert.doesNotMatch(html,/Already in your library/);
  }
 }
});

test('an imported Steam app stays disabled even when its launcher changes or is unavailable',()=>{
 const games=[{steam_app_id:949230,executable:'/usr/bin/steam'}];
 for(const executable of ['/usr/bin/steam','/usr/bin/flatpak',null]){
  const html=renderDiscovery(games,[candidate('Steam',949230,executable)]);
  assertSelectable(html,false);
  assert.match(html,/Add manually/);
 }
});

test('non-Steam discovery still matches imported executables',()=>{
 const games=[{steam_app_id:null,executable:'/usr/bin/prismlauncher'}];
 const existing=renderDiscovery(games,[candidate('Desktop entry',null,'/usr/bin/prismlauncher')]);
 assertSelectable(existing,false);
 assert.match(existing,/Add manually/);
 assertSelectable(renderDiscovery(games,[candidate('Desktop entry',null,'/usr/bin/other-game')]),true);
});

test('scan distinguishes games with identical names and keeps management separate',()=>{
 const html=renderDiscovery([],[42,43].map(id=>candidate('Steam',id,'/usr/bin/steam')));
 assert.match(html,/Steam ID 42/);
 assert.match(html,/Steam ID 43/);
 assert.doesNotMatch(html,/manage-steam/);
});

test('the reminder requires confirmed empty native launch options',()=>{
 const g={exe:'/usr/bin/steam',steam_app_id:42},state={pending:[],saved:[[42,false]],running:true};
 assert.ok(needsSteamSetup(g,state));
 for(const saved of [[],[[42,true]],[[42,null]]])assert.ok(!needsSteamSetup(g,{...state,saved}));
 assert.ok(!needsSteamSetup(g,{...state,pending:[{app:42}]}));
 assert.ok(needsSteamSetup(g,{...state,running:null}));
 assert.ok(needsSteamSetup(g,{...state,pending:[{app:43}],error:'Queue failed'}));
 assert.ok(!needsSteamSetup(g,{...state,saved:[],error:'Unavailable'}));
 assert.ok(!needsSteamSetup({...g,exe:'/usr/bin/flatpak'},state));
 const html=renderDiscovery([],[42,43].map(id=>candidate('Steam',id,'/usr/bin/flatpak')));
 assert.match(html,/Steam ID 43/);
});

test('only imported native Steam games with one matching profile reach setup',()=>{
 const rows=scanRows([candidate('Steam',42,'/usr/bin/steam'),candidate('Steam',11,'/usr/bin/flatpak'),candidate('Desktop entry',null,'/usr/bin/game')],[]);
 const game={steam_app_id:42,id:'77',exe:'/usr/bin/steam'};
 assert.deepEqual(importedChanges(rows,[game]),[{app:42,game:'77',enable:true}]);
 assert.throws(()=>importedChanges(rows,[]));
 assert.throws(()=>importedChanges(rows,[game,game]));
});
test('untrusted titles stay text and an unknown Steam state cannot request restart',()=>{
 const {html}=scanContent([{...candidate('Steam',7,'/usr/bin/steam'),name:'<img src=x>'},candidate('Steam',8,'/usr/bin/steam')],[],{running:null});
 assert.doesNotMatch(html,/<img|data-when/);
 assert.match(html,/&lt;img src=x&gt;/);
});

test('one eligible game opens a direct confirmation and retries without Steam changes',t=>{
 const submit={},form={querySelector:()=>submit};
 const previous=globalThis.document;
 globalThis.document={querySelector:()=>form};
 t.after(()=>{globalThis.document=previous;});
 for(const running of [true,false,null]){
  const game=candidate('Steam',7,'/usr/bin/steam');
  showScan([candidate('Steam',8,null),game],[],{running},(title,html)=>{
   assert.equal(title,'Add Discovered game to your library?');
   assert.match(html,/Launch options stay unchanged/);
   assert.doesNotMatch(html,/data-when|checkbox|restart/i);
  });
  assert.equal(form.selection.read().when,'skip');
  assert.deepEqual(form.selection.read().selected.map(r=>r.value),[game.candidate_id]);
  submit.disabled=true;
  form.selection.update();
  assert.equal(submit.disabled,false);
  assert.equal(submit.textContent,'Add game');
 }
});

test('empty scans, unavailable launchers and a full library offer only valid actions',()=>{
 assert.equal(scanContent([],[]).title,'No games found');
 assert.match(scanContent([candidate('Steam',7,null)],[]).html,/available launcher/);
 const full=scanContent([candidate('Steam',7,'/usr/bin/steam')],Array.from({length:256},()=>({})));
 assert.equal(full.title,'Library full');
 assert.doesNotMatch(full.html,/submit|add-game/);
 assert.match(scanContent([candidate('Steam',7,'/usr/bin/flatpak')],[]).html,/Flatpak Steam/);
 assert.match(scanContent([candidate('Desktop entry',null,'/game')],[]).html,/desktop entry/);
});

test('respect native launcher identity and preserve existing commands in mixed batches',async()=>{
 const {setupPlan,selectionLimit}=await import('../ui/steam-integration.mjs');
 const rows=[42,43,44].map(app=>({app}));
 const games=rows.map(({app})=>({id:String(app),steam_app_id:app,native_steam:true,exe:'/usr/lib/steam/bin_steam.sh'}));
 const changes=importedChanges(rows,games);
 assert.deepEqual(setupPlan(changes,{saved:[[42,null],[43,false],[44,true]]}),{eligible:[changes[1]],custom:[changes[0]]});
 assert.throws(()=>setupPlan(changes,{saved:[]}));
 assert.equal(selectionLimit(0),64);
 assert.equal(selectionLimit(250),6);
 assert.equal(selectionLimit(256),0);
});

test('multi-game import submits only checked eligible IDs within the catalog limit',t=>{
 const all={parentElement:{childNodes:[{},{}]}},submit={};
 const boxes=[0,1,2].map(index=>({checked:true,dataset:{index}}));
 const form={
  querySelector:selector=>selector==='[data-all]'?all:selector==='[type=submit]'?submit:null,
  querySelectorAll:selector=>selector.includes('data-index')?boxes:[]
 };
 const previous=globalThis.document;
 globalThis.document={querySelector:()=>form};
 t.after(()=>{globalThis.document=previous;});
 const games=Array.from({length:254},()=>({steam_app_id:1}));
 const items=[1,2,3,4].map(id=>({...candidate('Steam',id,'/usr/bin/steam'),candidate_id:String(id)}));
 showScan(items,games,{running:true},(_,html)=>assert.doesNotMatch(html,/data-when|steam-timing/));
 const ids=()=>form.selection.read().selected.map(r=>r.value);
 assert.deepEqual(ids(),['2','3']);
 assert.ok(boxes[2].disabled);
 boxes[0].checked=false;
 boxes[0].onchange();
 assert.ok(!boxes[2].disabled);
 boxes[2].checked=true;
 boxes[2].onchange();
 assert.deepEqual(ids(),['3','4']);
 assert.equal(form.selection.read().when,'skip');
 all.checked=false;
 all.onchange();
 assert.ok(submit.disabled);
 assert.deepEqual(ids(),[]);
});
