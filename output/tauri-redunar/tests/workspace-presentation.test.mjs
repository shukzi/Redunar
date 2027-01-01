import test from 'node:test';
import assert from 'node:assert/strict';

test('settings highlight glides from its painted position and snaps across rows or with reduced motion',async t=>{
  const frames=new Map(), listeners={};
  let selected=0, row=0, serial=0, plate;
  const preference={matches:false,addEventListener:(_,callback)=>listeners.motion=callback};
  const buttons=[0,1].map(index=>({
    dataset:{globalTab:String(index)},
    classList:{contains:()=>index===selected},
    getBoundingClientRect:()=>({left:120*index,width:80+20*index,height:50,bottom:50+row}),
  }));
  const group={
    dataset:{},isConnected:true,clientLeft:0,clientTop:0,scrollLeft:0,scrollTop:0,
    getBoundingClientRect:()=>({left:0,top:0}),matches:()=>true,closest:()=>null,
    querySelector:()=>plate,querySelectorAll:()=>buttons,
    append(node){plate=node;node.parentElement=this;},
  };
  const doc={
    documentElement:{dataset:{page:'global'}},addEventListener(){},
    querySelector:()=>null,querySelectorAll:selector=>selector.includes('.tabbar')?[group]:[],
    createElement:()=>({dataset:{},style:{},isConnected:true,setAttribute(){},hasAttribute(){return false;},removeAttribute(){}}),
  };
  const globals={
    document:doc,matchMedia:()=>preference,ResizeObserver:class {observe(){} disconnect(){}},
    addEventListener:(type,callback)=>listeners[type]=callback,
    requestAnimationFrame:callback=>{frames.set(++serial,callback);return serial;},
    cancelAnimationFrame:id=>frames.delete(id),
  };
  for(const [name,value] of Object.entries(globals)){
    const original=Object.getOwnPropertyDescriptor(globalThis,name);
    Object.defineProperty(globalThis,name,{value,configurable:true});
    t.after(()=>original?Object.defineProperty(globalThis,name,original):Reflect.deleteProperty(globalThis,name));
  }
  t.mock.method(performance,'now',()=>0);
  const {refreshWorkspacePresentation:refresh}=await import('../ui/workspace-presentation.mjs');
  function tick(time){
    assert.equal(frames.size,1);
    const [id,callback]=frames.entries().next().value;
    frames.delete(id);callback(time);
  }
  refresh();
  assert.equal(group.dataset.selectionIndicator,'line');
  assert.equal(plate.style.top,'48px');
  selected=1;refresh();tick(97.5);
  assert.equal(plate.style.left,'105px');
  assert.equal(plate.style.width,'97.5px');
  selected=0;refresh();
  assert.equal(plate.style.left,'105px');
  tick(195);
  assert.equal(plate.style.left,'0px');
  row=50;selected=1;refresh();
  assert.equal(plate.style.top,'98px');
  assert.equal(frames.size,0);
  selected=0;refresh();tick(97.5);
  preference.matches=true;listeners.motion();
  assert.equal(plate.style.left,'0px');
  tick(120);
  assert.equal(frames.size,0);
  listeners.pagehide();
});
