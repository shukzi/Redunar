import {test} from 'node:test';
import assert from 'node:assert/strict';
import {needsSteamSetup,scanContent,importedChanges,scanRows} from '../ui/steam-integration.mjs';
function renderDiscovery(games,candidates){
 return scanContent(candidates,games,{running:true}).html;
}
function candidate(source,source_id,launch_executable){
 return {candidate_id:'candidate',name:'Discovered game',source,source_id,launch_executable,install_directory:'/games/example',importable:Boolean(launch_executable)};
}
function assertSelectable(html,selectable){
 const checkbox=html.match(/<input[^>]*name="candidateId"[^>]*>/)?.[0];
 assert.ok(checkbox);
 assert.equal(/\bchecked\b/.test(checkbox),selectable);
 assert.equal(/\bdisabled\b/.test(checkbox),!selectable);
 const submit=html.match(/<button[^>]*type="submit"[^>]*>/)?.[0];
 assert.ok(submit);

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
  assert.match(html,/Already in your library/);
 }
});

test('non-Steam discovery still matches imported executables',()=>{
 const games=[{steam_app_id:null,executable:'/usr/bin/prismlauncher'}];
 const existing=renderDiscovery(games,[candidate('Desktop entry',null,'/usr/bin/prismlauncher')]);
 assertSelectable(existing,false);
 assert.match(existing,/Already in your library/);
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
 for(const change of [{running:null},{pending:[{app:42}]},{error:'Unavailable'}])assert.ok(!needsSteamSetup(g,{...state,...change}));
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
 const {html}=scanContent([{...candidate('Steam',7,'/usr/bin/steam'),name:'<img src=x>'}],[],{running:null});
 assert.doesNotMatch(html,/<img|data-when="restart"/);
 assert.match(html,/Steam status unavailable/);
 assert.doesNotMatch(html,/data-when=/);
});
test('scan offers only Yes and No and never schedules a change',()=>{
 for(const running of [true,false]){
  const {html}=scanContent([candidate('Steam',7,'/usr/bin/steam')],[],{running});
  assert.match(html,running?/Restart Steam to apply launch options/:/Set up Steam launch options/);
  assert.match(html,running?/data-when="restart">Yes/:/data-when="now">Yes/);
  assert.match(html,/data-when="skip">No/);
  assert.doesNotMatch(html,/data-when="closed"/);
 }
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
