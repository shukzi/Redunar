import test from 'node:test';
import assert from 'node:assert/strict';
import { mergeGameDrafts, setGameDraftField, setGameDraftLayout } from '../ui/game-drafts.mjs';
const saved = [{id:'a',revision:'a1',overrides:{}},{id:'b',revision:'b1',overrides:{overlay:false}}];
const base = () => new Map(saved.map(g=>[g.id,{...g.overrides}]));
test('saving B retains the unsaved A profile',()=>{
 const current=structuredClone(saved);current[0].overrides.overlay=false;current[1].overrides.overlay=true;
 const response=structuredClone(saved);response[1].overrides.overlay=true;response[1].revision='b2';
 const merged=mergeGameDrafts(response,current,base(),'b');
 assert.equal(merged[0].overrides.overlay,false);assert.equal(merged[1].revision,'b2');
 assert.deepEqual(response[0].overrides,{});
});
test('launch edits and imports retain both a pending override and reset to inheritance',()=>{
 const current=structuredClone(saved);current[0].overrides.captureMetrics=false;delete current[1].overrides.overlay;
 const response=structuredClone(saved);response[0].executable='/new/path';response.push({id:'c',revision:'c1',overrides:{}});
 const merged=mergeGameDrafts(response,current,base());
 assert.equal(merged[0].overrides.captureMetrics,false);assert.equal(merged[0].executable,'/new/path');
 assert.deepEqual(merged[1].overrides,{});assert.equal(merged.length,3);
});
test('concurrent saved revisions do not silently overwrite a dirty edit',()=>{
 const current=structuredClone(saved);current[0].overrides.overlay=false;
 const response=structuredClone(saved);response[0].revision='a2';response[0].overrides.captureMetrics=false;
 const merged=mergeGameDrafts(response,current,base());
 assert.equal(merged[0].revision,'a1');assert.equal(merged[0].savedRevision,'a2');
 assert.equal(merged[0].overrides.overlay,false);assert.equal(merged[0].overrides.captureMetrics,false);
});

test('manual revert restores inherited toggles, values and cleared shortcuts',()=>{
 const inherited={overlay:true,scale:100,palette:'Redunar',save30:'',microphoneGain:0};
 for(const [key,value] of Object.entries({overlay:false,scale:125,palette:'Mint',save30:'Ctrl+J',microphoneGain:6})){
  const draft={};
  setGameDraftField(draft,{},inherited,key,value);
  assert.deepEqual(draft,{[key]:value});
  setGameDraftField(draft,{},inherited,key,inherited[key]);
  assert.deepEqual(draft,{});
 }
});
test('manual revert retains saved explicit values, including an empty binding',()=>{
 const inherited={overlay:true,save30:'Ctrl+J'};
 const saved={overlay:true,save30:''};
 const draft={...saved};
 setGameDraftField(draft,saved,inherited,'overlay',false);
 setGameDraftField(draft,saved,inherited,'overlay',true);
 setGameDraftField(draft,saved,inherited,'save30','Ctrl+K');
 setGameDraftField(draft,saved,inherited,'save30','');
 assert.deepEqual(draft,saved);
});
test('metric reverts ignore order and preserve unrelated draft changes',()=>{
 const inherited={metrics:['FPS','GPU load']};
 const draft={scale:125};
 setGameDraftField(draft,{},inherited,'metrics',['FPS']);
 setGameDraftField(draft,{},inherited,'metrics',['GPU load','FPS']);
 assert.deepEqual(draft,{scale:125});
});

test('leaving FPS only restores each panel preset and its inheritance',()=>{
 for(const inheritedPreset of ['Compact','Detailed','Custom']){
  for(const saved of [{},{preset:'Detailed'},{preset:'Custom'}]){
   const inherited={layout:'Telemetry',preset:inheritedPreset};
   const draft={...saved};
   const previous=setGameDraftLayout(draft,saved,inherited,'FPS only');
   assert.equal(draft.preset,'FPS only');
   setGameDraftLayout(draft,saved,inherited,'Ribbon',previous);
   assert.deepEqual(draft,{...saved,layout:'Ribbon'});
   setGameDraftLayout(draft,saved,inherited,'Telemetry',previous);
   assert.deepEqual(draft,saved);
  }
 }
});

test('saved and inherited FPS only can open either panel and revert cleanly',()=>{
 for(const saved of [{},{preset:'FPS only'}]){
  for(const layout of ['Telemetry','Ribbon']){
   const inherited={layout:'Telemetry',preset:'FPS only'};
   const draft={...saved,scale:125};
   setGameDraftLayout(draft,saved,inherited,layout);
   assert.equal(draft.preset,'Compact');
   assert.equal(draft.layout??inherited.layout,layout);
   setGameDraftLayout(draft,saved,inherited,'FPS only');
   assert.deepEqual(draft,{...saved,scale:125});
  }
 }
});

test('restoring an inherited panel preset follows the latest Global value',()=>{
 const inherited={layout:'Telemetry',preset:'Detailed'},saved={preset:'Compact'};
 const draft={};
 const previous=setGameDraftLayout(draft,saved,inherited,'FPS only');
 inherited.preset='Custom';
 setGameDraftLayout(draft,saved,inherited,'Telemetry',previous);
 assert.deepEqual(draft,{});
});
