// Two requests at a time, bounded per-window cache, and no list replacement.
// Local cache misses are normal for launcher-agnostic games.
const cache=new Map(), banners=new Map(), posters=new Map(), inflight=new Map();
let active=0;
const CACHE_BYTES=12*1024*1024;
let cachedBytes=0;
function remember(id,url){
 cachedBytes-=(cache.get(id)?.length||0)*2;cache.delete(id);cache.set(id,url);cachedBytes+=(url?.length||0)*2;
 while(cache.size>64||cachedBytes>CACHE_BYTES){const first=cache.keys().next().value;cachedBytes-=(cache.get(first)?.length||0)*2;cache.delete(first);}
}
const artworkNodes=root=>root.querySelectorAll('[data-poster],[data-banner]');
const identity=node=>{const kind=node.hasAttribute('data-banner')?'banner':'poster';const id=node.dataset[kind];return {kind,id,key:`${kind}:${id}`};};
function paintNode(node,key,url){
  if(!url||node.querySelector('img'))return;
  const img=document.createElement('img');img.alt='';img.loading='lazy';img.decoding='async';img.src=url;
  const fallback=[...node.childNodes].map(child=>child.cloneNode(true));
  img.addEventListener('error',()=>{remember(key,null);node.replaceChildren(...fallback);},{once:true});
  node.replaceChildren(img);
}
function paint(root,key,url){
  if(!root.isConnected)return;
  for(const node of artworkNodes(root))if(identity(node).key===key)paintNode(node,key,url);
}
// A new render replaces its root's previous work. Keep a cursor over the
// existing nodes so long lists can finish without queuing a request per game.
function* requests(nodes,banner){
  for(const node of nodes){
    if(node.hasAttribute('data-banner')!==banner||node.querySelector('img'))continue;
    const item=identity(node);
    if(cache.has(item.key))paintNode(node,item.key,cache.get(item.key));
    else yield item;
  }
}
function drain(){
  while(active<2&&(banners.size||posters.size)){
    const queue=banners.size?banners:posters;
    const [root,{items,call}]=queue.entries().next().value;
    if(!root.isConnected){queue.delete(root);continue;}
    const next=items.next();
    if(next.done){queue.delete(root);continue;}
    const {key,kind,id}=next.value;
    if(inflight.has(key)){inflight.get(key).add(root);continue;}
    active++;inflight.set(key,new Set([root]));
    call(kind==='banner'?'game_banner':'game_poster',{gameId:id}).then(bytes=>{
      let url=null;
      if(Array.isArray(bytes)&&bytes.length>0&&bytes.length<=1048576){
        let binary='';for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.slice(i,i+8192));
        url=`data:${bytes[0]===137?'image/png':'image/jpeg'};base64,${btoa(binary)}`;
      }
      remember(key,url);
      for(const target of inflight.get(key))paint(target,key,url);
    }).catch(()=>{}).finally(()=>{active--;inflight.delete(key);drain();});
  }
}
export function loadGameArtwork(root,call){
  const nodes=artworkNodes(root);
  for(const node of nodes){
    const {key}=identity(node);
    if(cache.has(key))paintNode(node,key,cache.get(key));
    else inflight.get(key)?.add(root);
  }
  banners.set(root,{items:requests(nodes,true),call});
  posters.set(root,{items:requests(nodes,false),call});
  drain();
}
