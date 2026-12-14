import {test} from 'node:test';
import assert from 'node:assert/strict';
import {canRetryShortcuts} from '../ui/shortcut-state.mjs';

test('saved shortcuts can retry failed activation without a configuration write',()=>{
  for(const state of ['Inactive','Unavailable','Denied'])assert.equal(canRetryShortcuts({state},['','Alt+Z']),true);
  for(const state of ['Active','Starting'])assert.equal(canRetryShortcuts({state},['Alt+Z']),false);
  assert.equal(canRetryShortcuts({state:'Unavailable'},['',' ']),false);
});

import {capturedShortcut} from '../ui/shortcut-state.mjs';
test('listening captures supported chords and rejects unsupported keys',()=>{
 assert.equal(capturedShortcut({key:'Tab',shiftKey:true}),'Shift+Tab');
 assert.equal(capturedShortcut({key:'F12',ctrlKey:true}),'Ctrl+F12');
 assert.equal(capturedShortcut({key:'Delete'}),'');
 assert.equal(capturedShortcut({key:'Alt'}),null);
 for(const key of ['ArrowLeft','F13','+'])assert.throws(()=>capturedShortcut({key}));
});
