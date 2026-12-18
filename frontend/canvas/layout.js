// Persistent keys use page and step IDs, never the transient order in the graph.
const live=location.protocol==="http:" && location.hostname==="127.0.0.1";
const stateKey="mitawa.nav:"+initialLayout.workspace;
const scope=()=>page<0?[system?"system":platform,"",""]:["logic",flow[page].id,path.at(-1)||""];
const graphKey=()=>JSON.stringify(scope());
const positionKey=(id,key=graphKey())=>JSON.stringify([key,id]);
const savedViews=new Map(), generations=new Map(), layout=new Map();
for(const entry of initialLayout.views){
  const key=JSON.stringify(entry.scope);
  generations.set(key,entry.generation);
  if(entry.camera)savedViews.set(key,entry.camera);
  for(const [id,x,y] of entry.positions)layout.set(positionKey(id,key),{x,y});
}
let page=-1, path=[], cards=[], selected=-1, tab=0, focusCase="", system=false, hand=false;
let view={x:0,y:0,z:1}, miniBox, space=false;
let saveTimer, noticeTimer, sending=false, conflict=false;
const queue=[];
function notice(text,action=""){
  const el=$("layoutNotice");
  clearTimeout(noticeTimer);
  el.hidden=false;
  el.innerHTML=esc(text)+(action?btn(action,"",action==="retryLayout"?"重试":"重新载入"):"");
  if(!action)noticeTimer=setTimeout(()=>{el.hidden=true},1650);
}
function camera(){
  const {x,y,z}=beforePanel||view;
  return [(canvasWidth()/2-x)/z,(stage.clientHeight/2-y)/z,z];
}
async function sendLayout(){
  if(sending||!queue.length||conflict)return;
  sending=true;
  notice("正在保存布局…");
  try{
    while(queue.length){
      const item=queue[0], key=JSON.stringify(item.scope);
      const generation=generations.get(key)||0;
      const body=JSON.stringify({...item,workspace:initialLayout.workspace,generation});
      const res=await fetch("layout",{method:"POST",body,headers:{"Content-Type":"application/json"},
        keepalive:new Blob([body]).size<60000});
      if(res.status===409){
        conflict=true;
        notice("布局未保存，其他窗口或项目已变更。","reloadLayout");
        return;
      }
      if(!res.ok||Number(await res.text())!==generation+1)throw Error();
      generations.set(key,generation+1);
      queue.shift();
    }
    notice("布局已保存");
  }catch{notice("布局未保存","retryLayout")}
  finally{sending=false}
}
function persist(reset=false){
  clearTimeout(saveTimer);saveTimer=null;
  if(!cards.length||conflict)return;
  const key=graphKey(), cam=reset?null:camera();
  const positions=[];
  if(reset)savedViews.delete(key);
  else{
    savedViews.set(key,cam);
    for(const c of cards){
      const k=positionKey(c.n.id);
      // Freeze the surrounding arrangement on the first edit. Later send only deltas.
      const saved=layout.get(k);
      if(!saved||saved.x!==c.x||saved.y!==c.y)positions.push([c.n.id,c.x,c.y]);
      layout.set(k,{x:c.x,y:c.y});
    }
  }
  if(!live){notice("离线快照 · 仅本次预览");return}
  queue.push({scope:scope(),positions,camera:cam,reset});
  sendLayout();
}
function movedViewport(){
  // Translate the center of the reduced inspector viewport to a full-width canvas.
  if(beforePanel)beforePanel={x:view.x+(canvasWidth()-stage.clientWidth)/2,y:view.y,z:view.z};
}
function deferViewport(){
  clearTimeout(saveTimer);
  saveTimer=setTimeout(()=>persist(),240);
}
function flushViewport(){
  if(saveTimer)persist();
}
function restoreCamera(){
  const saved=savedViews.get(graphKey());
  const legacy=page<0&&!system&&platform==="web"&&!generations.has(graphKey())&&savedViews.get(JSON.stringify(["product","",""]));
  if(saved)center(...saved);
  else if(legacy)center(legacy[0]*1.5,legacy[1],legacy[2]);
  else initialView();
}
function routeFor(target){
  if(!target||target[0]!=="logic")return [-1,[],target?.[0]==="system"];
  const i=flow.findIndex(n=>n.id===target[1]);
  if(i<0||!flow[i].logic?.length)return [-1,[],false];
  function find(nodes){
    for(const n of nodes){
      if(!n.children?.length)continue;
      if(n.id===target[2])return [n.id];
      const tail=find(n.children);
      if(tail)return [n.id,...tail];
    }
  }
  return [i,target[2]?find(flow[i].logic)||[]:[],true];
}
function saveNavigation(){
  try{
    sessionStorage.setItem(stateKey,JSON.stringify({scope:scope(),selected:cards[selected]?.n.id,tab,focusCase}));
  }catch{}
}
// Recover an adjusted layout from a still-open preview tab on the first upgrade.
// Only accept node IDs that still belong to that page and path.
function adoptPreviousTab(){
  if(!live||initialLayout.views.length)return;
  const legacyKey="mitawa.canvas:"+data.title+":"+location.pathname;
  let previous;
  try{
    previous=JSON.parse(sessionStorage.getItem(legacyKey));
    sessionStorage.removeItem(legacyKey);
  }catch{return}
  if(!previous?.layout)return;
  const moved=new Map();
  for(const [k,v] of Object.entries(previous.layout)){
    try{
      const [oldKey,id]=JSON.parse(k);
      const [mode,i,...route]=JSON.parse(oldKey);
      if(!Number.isFinite(v.x)||!Number.isFinite(v.y))continue;
      let nodes=i<0?flow:flow[i].logic;
      for(const parent of route)nodes=nodes.find(n=>n.id===parent).children;
      if(!nodes.some(n=>n.id===id))continue;
      moved.set(oldKey,[i,route,mode]);
    }catch{continue}
  }
  for(const [oldKey,args] of moved){
    navigate(...args);
    for(const c of cards){
      const xy=previous.layout[JSON.stringify([oldKey,c.n.id])];
      if(Number.isFinite(xy?.x)&&Number.isFinite(xy?.y)){c.x=xy.x;c.y=xy.y}
    }
    const cam=previous.savedViews?.[oldKey];
    if(cam&&[cam.x,cam.y,cam.z].every(Number.isFinite))view=cam;
    persist();
  }
}
function startCanvas(){
  adoptPreviousTab();
  let nav;
  try{
    nav=JSON.parse(sessionStorage.getItem(stateKey));
    sessionStorage.removeItem(stateKey);
  }catch{}
  nav=nav||userView;
  navigate(...routeFor(nav?.scope||initialLayout.active));
  started=true;
  const idx=cards.findIndex(c=>c.n.id===nav?.selected);
  if(idx>=0){
    started=false;
    inspect(idx,nav.tab,nav.focusCase);
    started=true;
  }
}
