import {icon} from './icons.mjs';

export function libraryPicker({game, games, dirty, escape, mark, select, artwork}) {
 const trigger=()=>document.querySelector('#choose-game');
 const popup=()=>document.querySelector('#game-picker');
 const search=()=>document.querySelector('#game-search');
 function rows(query=''){
  const filter=query.trim().toLocaleLowerCase();
  return games().filter(g=>g.name.toLocaleLowerCase().includes(filter)).map(g=>{
   const selected=g.id===game().id;
   const status=dirty(g)?'Unsaved changes':Object.keys(g.overrides).length?'Custom settings':'';
   return `<button type="button" class="library-game ${selected?'selected':''}" data-pick-game="${escape(g.id)}" aria-pressed="${selected}">
    ${mark(g)}<span><strong>${escape(g.name)}</strong><small>${escape(g.launcher)}<span data-profile-status ${status?'':'hidden'}>${status?' · '+status:''}</span></small></span>
    ${selected?icon('success'):''}</button>`;
  }).join('') || '<p class="empty" role="status">No matching games</p>';
 }
 function markup(g){
  return `<div class="game-picker">
   <button id="choose-game" data-game-id="${escape(g.id)}" aria-expanded="false" aria-controls="game-picker" aria-label="Switch game, ${escape(g.name)}">
    ${mark(g)}<span class="game-picker-label"><small>Switch game</small><strong>${escape(g.name)}</strong></span>
    <span class="game-picker-arrow">${icon('chevron-down')}</span>
   </button>
   <div id="game-picker" hidden>
    <div class="picker-search"><label class="search">${icon('search')}<input id="game-search" type="search" autocomplete="off" placeholder="Find a game" aria-label="Find a game"></label></div>
    <div id="library-list" tabindex="-1" role="group" aria-label="Games"></div>
   </div>
  </div>`;
 }
 function updateClearance(){
  const list=document.querySelector('#library-list');
  list.classList.toggle('is-scrollable',list.scrollHeight>list.clientHeight);
 }
 function populate(){
  const list=document.querySelector('#library-list');
  list.innerHTML=rows(search().value);
  list.scrollTop=0;artwork();
 }
 function close(restore=false){
  if(!popup()||popup().hidden)return;
  popup().hidden=true;trigger().setAttribute('aria-expanded','false');
  if(restore)trigger().focus({preventScroll:true});
 }
 function position(){
  const panel=popup();if(!panel||panel.hidden)return;
  const rect=trigger().getBoundingClientRect();
  const top=document.querySelector('.window-content').getBoundingClientRect().top;
  if(rect.bottom<=top||rect.top>=innerHeight){close();return;}
  const right=Math.max(12,Math.min(innerWidth-rect.right,innerWidth-panel.offsetWidth-12));
  const toast=document.querySelector('#toast:not([hidden])')?.getBoundingClientRect();
  const overlaps=toast&&toast.right>innerWidth-right-panel.offsetWidth&&toast.left<innerWidth-right;
  const above=rect.top-top-20,below=(overlaps?toast.top:innerHeight)-rect.bottom-20;
  const upward=below<320&&above>below;
  panel.style.maxHeight=Math.max(130,upward?above:below)+'px';
  panel.style.top=upward?'auto':(rect.bottom+8)+'px';
  panel.style.bottom=upward?(innerHeight-rect.top+8)+'px':'auto';
  panel.style.right=right+'px';
  updateClearance();
 }
 window.addEventListener('resize',position);
 document.addEventListener('scroll',event=>{if(event.target===document.querySelector('.window-content'))position();},true);
 function open(){
  search().value='';populate();
  popup().hidden=false;trigger().setAttribute('aria-expanded','true');
  position();
  search().focus({preventScroll:true});
  const list=document.querySelector('#library-list'),current=list.querySelector('.selected');
  if(current)list.scrollTop=Math.max(0,current.offsetTop-(list.clientHeight-current.offsetHeight)/2);
 }
 document.addEventListener('click',event=>{
  if(event.target.closest('#choose-game')){popup().hidden?open():close(true);return;}
  const item=event.target.closest('[data-pick-game]');
  if(item){
   close();select(item.dataset.pickGame);trigger()?.focus({preventScroll:true});return;
  }
 },true);
 // WebKit can move focus to the workspace during a scrollbar press.
 // Dismiss on an outside press or keyboard navigation away from the picker.
 document.addEventListener('pointerdown',event=>{if(!event.target.closest('.game-picker'))close();},true);
 document.addEventListener('focusin',event=>{
  if(document.documentElement.dataset.input==='keyboard'&&!event.target.closest('.game-picker'))close();
 });
 document.addEventListener('input',event=>{
  if(event.target.id==='game-search'&&!popup().hidden){populate();updateClearance();}
 });
 document.addEventListener('keydown',event=>{
  if(!trigger())return;
  if(event.key==='Escape'&&document.querySelector('.game-more[open]')){
   const menu=document.querySelector('.game-more[open]');menu.open=false;menu.querySelector('summary').focus();return;
  }
  if(event.target===trigger()&&event.key==='ArrowDown'){event.preventDefault();open();return;}
  if(popup().hidden)return;
  if(event.key==='Escape'){event.preventDefault();event.stopPropagation();close(true);return;}
  const items=[...popup().querySelectorAll('[data-pick-game]')],index=items.indexOf(event.target);
  if(event.target!==search()&&index<0)return;
  if(event.key==='Enter'&&event.target===search()){event.preventDefault();items[0]?.click();return;}
  if(!['ArrowUp','ArrowDown'].includes(event.key))return;
  event.preventDefault();
  const next=event.key==='ArrowDown'?index+1:index<0?items.length-1:index-1;
  (items[next]||search()).focus();
 },true);
 return {markup};
}
