"use strict";
const $ = id => document.getElementById(id);
const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({
  "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"
})[c]);
const icons = {
  grid:"M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  phone:"M7 2h10q2 0 2 2v16q0 2-2 2H7q-2 0-2-2V4q0-2 2-2 M11 18h2",
  logic:"M9 2h6v5H9z M12 7v5M5 16v-4h14v4 M2 16h6v5H2z M16 16h6v5h-6z",
  history:"M3 5v5h5 M3 10a9 9 0 1 1 1 7 M12 7v5l4 2",
  search:"M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0 M15 15l6 6",
  right:"M9 6l6 6-6 6", cross:"M6 6l12 12M6 18 18 6",
  plus:"M12 5v14M5 12h14", minus:"M5 12h14",
  pointer:"M4 3l16 9-7 1-3 7z",
  hand:"M6 13V6a1.7 1.7 0 0 1 3.4 0v5-7a1.7 1.7 0 0 1 3.4 0v7-6a1.7 1.7 0 0 1 3.4 0v7-4a1.7 1.7 0 0 1 3.4 0v7q0 7-7 7-4 0-6-3l-4-6q1-3 3.4 0Z",
  fit:"M3 9V4h5 M16 4h5v5 M21 15v5h-5 M8 20H3v-5 M8 8h8v8H8z",
  reset:"M4 4v6h6 M4 10a8.5 8.5 0 1 1 1 7",
  help:"M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M9 9a3 3 0 1 1 5 2l-2 2v1 M12 17v.2",
  tests:"M9 4H5v17h14V4h-4 M9 2h6v4H9z M8 13l3 3 5-6",
  branch:"M5 3v15a3 3 0 1 0 .1 0 M5 15q13 0 13-7 M18 8a3 3 0 1 1 .1 0",
  decision:"M12 2l10 10-10 10L2 12z M12 8v5 M12 16v.1",
  expand:"M14 4h6v6M20 4l-7 7M10 20H4v-6 M4 20l7-7",
  back:"M20 12H4 M10 6l-6 6 6 6",
  layers:"M2 7l10-5 10 5-10 5z M2 12l10 5 10-5M2 17l10 5 10-5"
};
const icon = k => `<svg class="ico ${k==='right'?'chev':''}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${icons[k]}"/></svg>`;
const op = (a,v="") => `data-op="${a}" data-key="${esc(v)}"`;
function btn(a, value, body, title="", cls="") {
  return `<button ${op(a,value)} class="${cls}" ${title?`title="${esc(title)}" aria-label="${esc(title)}"`:""}>${body}</button>`;
}
const names = {impact:data.selection?.triage?"已分流":"影响待核",pass:"通过",fail:"失败",blocked:"受阻",unverified:"未验证",partial:"部分验证",stale:"待复测",warn:"待核"};
const badge = s => `<span class="status ${esc(s)}">${esc(names[s]||"未验证")}</span>`;
const image = x => /^data:image\/(?:png|jpeg|webp|svg\+xml);base64,[a-zA-Z0-9+/=]+$/.test(x||"") ? x : "";
const date = x => String(x||"").replace("T"," ").slice(0,19);
const clamp = (x,l,h) => Math.min(h,Math.max(l,x));
const archived=[],indices=new Map();
data.flow=data.flow.filter((n,i)=>{
  if(!n.reviewState?.trashed){indices.set(i,indices.size);return true}
  archived.push({n,entries:Object.fromEntries(Object.entries(data.cases).filter(([,c])=>c.node===i))});
  return false;
});
for(const [k,c] of Object.entries(data.cases)){
  if(indices.has(c.node))c.node=indices.get(c.node);
  else delete data.cases[k];
}
data.events=(data.events||[]).filter(e=>indices.has(e.node)).map(e=>({...e,node:indices.get(e.node)}));
const flow = data.flow, cases = Object.entries(data.cases), stage = $("stage"), modal = $("modal");
const byPage = i => cases.filter(([,c])=>c.node===i);
const problems = cases.filter(([,c])=>c.lane==="verify"&&["fail","blocked"].includes(c.status));
const pending = cases.filter(([,c])=>c.lane==="verify"&&!["pass","fail","blocked"].includes(c.status));
const changed = Object.values(data.scans).reduce((n,r)=>n+r.files.length,0);
const divider = '<span class="divider"></span>';
const flat = nodes => (nodes||[]).flatMap(n=>[n,...flat(n.children)]);
const titles = ["用例","逻辑","历史","关联 PR"];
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
function status(rows,step){
  const values=rows.map(([,c])=>{
    if(c.lane==="todo")return "unverified";
    if(c.lane==="impact")return "impact";
    if(!step||c.status==="stale"||!c.history.length)return c.status;
    const obs=c.history[0].observations?.[step.id];
    if(!obs)return "unverified";
    return obs[0]==="warn"?"partial":obs[0];
  });
  for(const s of ["fail","blocked","stale"]) if(values.includes(s)) return s;
  if(values.includes("impact")&&values.every(v=>v==="impact"||v==="pass"))return "impact";
  if(values.every(v=>v==="unverified"))return "unverified";
  return values.every(v=>v==="pass")?"pass":"partial";
}
function graph(){
  let nodes=page<0?flow:flow[page].logic||[];
  for(const id of path)nodes=nodes.find(n=>n.id===id).children;
  return nodes;
}

function related(i,n){
  if(page<0)return byPage(i);
  const keys=new Set(flat([n]).map(s=>s.id));
  return byPage(page).filter(([,c])=>c.steps.some(k=>keys.has(k)));
}
function build(){
  const nodes=graph(), product=page<0&&!system;
  const cols=nodes.length<=5?4:Math.max(4,Math.ceil(Math.sqrt(nodes.length*1.6)));
  const hasImages=product&&nodes.some(n=>previewOf(n));
  const web=product&&platform==="web";
  const cardWidth=web?400:product?240:244;
  const rows=new Map();
  cards=nodes.map((n,i)=>{
    const col=Number.isFinite(n.x)?n.x:i%cols, row=Number.isFinite(n.y)?n.y:Math.floor(i/cols);
    const tall=product&&!!previewOf(n);
    const h=tall?(web?334:603):product&&hasImages?126:162;
    rows.set(row,Math.max(h,rows.get(row)||0));
    const matches=related(i,n);
    let saved=layout.get(positionKey(n.id));
    if(!saved&&web&&!generations.has(graphKey())){
      const old=layout.get(positionKey(n.id,JSON.stringify(["product","",""])));
      if(old)saved={x:old.x*1.5,y:old.y};
    }
    return {i,n,col,row,tall,matches,w:cardWidth,h,saved,
            status:page<0?(n.status==="stale"&&status(matches)==="impact"?"impact":n.status):status(matches,n)};
  });
  const levels=new Map();
  let y=0;
  for(const [key,height] of [...rows].sort(([a],[b])=>a-b)){
    levels.set(key,y); y+=height+(hasImages?65:92);
  }
  const placed=[];
  for(const c of [...cards].sort((a,b)=>Number(!!b.saved)-Number(!!a.saved))){
    c.x=c.saved?.x??c.col*(cardWidth+94);
    c.y=c.saved?.y??levels.get(c.row);
    if(!c.saved){
      // A new node must yield to every saved position, including later siblings.
      const band=placed.filter(p=>c.y<p.y+p.h+24&&p.y<c.y+c.h+24).sort((a,b)=>a.x-b.x);
      for(const p of band){
        if(c.x+c.w+24<=p.x)break;
        if(c.x<p.x+p.w+24)c.x=p.x+p.w+90;
      }
    }
    placed.push(c);
    c.edges=c.n.next??(c.i+1<cards.length?[[cards[c.i+1].n.id,""]]:[]);
  }
}
function canOpen(c){return !!(page<0?c.n.logic:c.n.children)?.length}
function productMissing(n){
  if(page>=0||system||!n.previews&&!n.image)return "";
  return platform==="h5"?"暂无 H5 预览 · ":"暂无 Web 预览 · ";
}
function drawCards(){
  $("nodes").innerHTML=cards.map(c=>{
    const {i,n,x,y,w,h,tall,matches}=c;
    const type=n.kind==="decision"?"decision":page<0&&system?"layers":page<0?"branch":"logic";
    const title=`<b title="${esc(n.name)}">${tall?`<span class="index">${String(i+1).padStart(2,"0")}</span>`:""}${esc(n.name)}</b>`;
    const label=page<0&&n.reviewState&&n.reviewState.pending.length?'<span class="status warn">待评审</span>':badge(c.status);
    const head=tall?`<div class="caption">${title}${label}</div>`:"";
    const body=tall?`<img draggable="false" class="preview" alt="${esc(n.name)}" src="${previewOf(n)}" style="height:${c.h-84}px"><small class="previewTag">${esc(previewLabel(n))}</small>`:
      `<div class="info"><div class="spread"><div class="row"><span class="type">${icon(type)}</span>${title}</div>${label}</div>
        <p>${productMissing(n)}${esc(n.desc||matches[0]?.[1].expect||"尚未记录业务规则")}</p></div>`;
    const count=btn("inspect",i,icon("tests")+matches.length+" 条用例",n.name+" · 用例");
    const more=canOpen(c)?btn("enter",i,icon("logic")+(page<0?"展开逻辑":"深入流程"),n.name+" · 展开逻辑"):
      btn("inspect",i,"查看详情"+icon("right"),n.name+" · 详情");
    return `<article class="node ${tall?"":"small"} ${type} ${selected===i?"selected":""}" tabindex="0" data-i="${i}" data-status="${c.status}" aria-label="${esc(n.name)}，${names[c.status]}" style="left:${x}px;top:${y}px;width:${w}px;height:${h}px">
       ${head}<div class="card">${body}<div class="foot">${count}${more}</div></div></article>`;
  }).join("");
  drawLines();
  drawTree(true);
}
function drawLines(){
  const map=new Map(cards.map(c=>[c.n.id,c]));
  let lines='<defs><marker id="arrow" markerWidth="7" markerHeight="7" refX="5" refY="3" orient="auto"><path d="M0 0L6 3 0 6" fill="none" stroke="#90a3c4" stroke-width="1.25"/></marker></defs>';
  for(const a of cards)for(const [id,label] of a.edges){
    const b=map.get(id);
    if(!b)continue;
    const dx=b.x-a.x,dy=b.y-a.y;
    const horiz=Math.abs(dx)>Math.abs(dy)*.8;
    const x=a.x+(horiz?(dx>0?a.w:0):a.w/2),y=a.y+(horiz?a.h/2:a.h*(dy>0?1:0));
    const u=b.x+(horiz?(dx>0?-7:b.w+7):b.w/2),v=b.y+(horiz?b.h/2:(dy>0?-7:b.h+7));
    const mx=(x+u)/2,my=(y+v)/2;
    const d=a===b?`M${x} ${y}c-70 0 -70 -55 -8 -55`:
      `M${x} ${y}C${horiz?mx:x} ${horiz?y:my} ${horiz?mx:u} ${horiz?v:my} ${u} ${v}`;
    lines+=`<path d="${d}" stroke="#96a9c8" stroke-width="1.75" fill="none" marker-end="url(#arrow)"/><circle cx="${x}" cy="${y}" r="3" fill="#96a9c8"/>`;
    if(label)lines+=`<text x="${mx+(horiz?0:12)}" y="${my+(horiz?-10:5)}" text-anchor="${horiz?"middle":"start"}" font-size="12" font-weight="550" fill="#627596" stroke="#f6f8fc" stroke-width="5" paint-order="stroke">${esc(label)}</text>`;
  }
  $("wires").innerHTML=lines;
}
function chrome(){
  $("project").textContent=data.title;
  document.title="Mitawa · "+data.title;
  $("source").textContent=data.demo?"演示项目":location.protocol==="http:"?"本地同步":"离线快照";
  $("source").title=data.note||"";
  $("modes").innerHTML=[["phone","产品画布"],["logic","系统逻辑"]].map(([ic,t],i)=>
    btn("mode",i,(i?icon(ic):desktopIcon)+t,"",Number(system)===i?"active":"")).join("");
  $("actions").innerHTML=btn("search","",icon("search")+'<kbd>⌘ K</kbd>',"搜索页面、逻辑和用例")+
    btn("changes","",icon("history")+`<span class="long">变更记录${changed?" · "+changed:""}</span>`,"变更记录")+
    btn("help","",icon("help"),"操作指南");
  let crumb=btn("depth",-1,icon(page<0?"grid":"back")+(page<0?"全部流程 · "+flow.length:"全部流程"));
  if(page>=0){
    crumb+=icon("right")+btn("depth",0,esc(flow[page].name));
    for(const [i,id] of path.entries()){
      crumb+=icon("right")+btn("depth",i+1,esc(flat(flow[page].logic).find(n=>n.id===id).name));
    }
  }
  if(innerWidth<760&&page<0)crumb+=btn("fit","",icon("fit")+"看全图");
  if(page<0&&!system)crumb+=divider+btn("platform","web",desktopIcon+"Web","",platform==="web"?"active":"")+
    btn("platform","h5",icon("phone")+"H5","",platform==="h5"?"active":"");
  $("context").innerHTML=crumb;
  $("context").scrollLeft=page<0?0:$("context").scrollWidth;
  $("filters").innerHTML=btn("group","all",icon("tests")+"用例 "+cases.length)+divider+
    btn("group","bad",`<i class="dot" style="color:#e35460"></i>异常 ${problems.length}`)+
    btn("group","pending",`<i class="dot" style="color:#d39a34"></i>待核 ${pending.length}`);
  $("tools").innerHTML=btn("hand",0,icon("pointer"),"选择与移动节点 (V)",hand?"":"active")+
    btn("hand",1,icon("hand"),"抓手 (H)",hand?"active":"")+divider+
    btn("minus","",icon("minus"),"缩小")+'<button id="percent" data-op="one" title="实际大小"></button>'+
    btn("plus","",icon("plus"),"放大")+btn("fit","",icon("fit"),"适应画布 (F)")+
    divider+btn("reset","",icon("reset"),"恢复当前布局");
  stage.classList.toggle("hand",hand||space);
  $("hint").textContent=data.demo?"示例数据  ·  拖动画布，滚轮缩放":"拖动平移  ·  滚轮缩放  ·  双击展开";
}
function bounds(){
  if(!cards.length)return {x:0,y:0,w:1,h:1};
  const x=Math.min(...cards.map(c=>c.x)),y=Math.min(...cards.map(c=>c.y));
  return {x,y,w:Math.max(...cards.map(c=>c.x+c.w))-x,h:Math.max(...cards.map(c=>c.y+c.h))-y};
}
function minimap(){
  const b=bounds(), {x,y,z}=view;
  const scale=Math.min(134/b.w,72/b.h);
  const left=(146-b.w*scale)/2-b.x*scale,top=(84-b.h*scale)/2-b.y*scale;
  miniBox={left,top,scale};
  const text=cards.map(c=>`<rect x="${left+c.x*scale}" y="${top+c.y*scale}" width="${c.w*scale}" height="${c.h*scale}" fill="${c.i===selected?"#597af8":c.status==="fail"?"#f0979e":"#cdd7ea"}" rx="2"/>`).join("");
  $("mini").innerHTML=`<svg viewBox="0 0 146 84">${text}<rect x="${left-x/z*scale}" y="${top-y/z*scale}" width="${stage.clientWidth/z*scale}" height="${stage.clientHeight/z*scale}" fill="#4068ff0a" stroke="#6484ed" rx="3"/></svg>`;
}
let frame;
function paint(){
  const {x,y,z}=view;
  $("world").style.transform=`translate(${x}px,${y}px) scale(${z})`;
  stage.style.backgroundPosition=`${x}px ${y}px`;
  stage.style.backgroundSize=`${clamp(20*z,12,42)}px ${clamp(20*z,12,42)}px`;
  stage.classList.toggle("far",z<.48);
  $("percent").textContent=Math.round(z*100)+"%";
  cancelAnimationFrame(frame);
  frame=requestAnimationFrame(minimap);
}
function center(x,y,z){
  view={x:stage.clientWidth/2-x*z,y:stage.clientHeight/2-y*z,z};
  paint();
}
function fit(){
  const b=bounds(),w=stage.clientWidth,h=stage.clientHeight,phone=innerWidth<=800;
  const top=phone||w<636?116:88;
  const mini=$("mini");
  const bottom=phone?84:mini.offsetHeight?h-mini.offsetTop+10:97;
  const z=clamp(Math.min((w-(phone?30:90))/b.w,(h-top-bottom)/b.h),.025,page<0?1.18:1.28);
  center(b.x+b.w/2,b.y+b.h/2+(bottom-top)/(2*z),z);
}
function initialView(){
  if(!cards.length||stage.clientWidth>=760){fit();return}
  const c=cards[0];
  const z=Math.min(1.16,(stage.clientWidth-88)/c.w,(stage.clientHeight-202)/c.h);
  if(z<.2){fit();return}
  center(c.x+c.w/2+15/z,c.y+c.h/2-18/z,z);
}
function zoom(target,x=stage.clientWidth/2,y=stage.clientHeight/2){
  const z=clamp(target,.025,4),factor=z/view.z;
  view={x:x-(x-view.x)*factor,y:y-(y-view.y)*factor,z};
  paint();
}
let beforePanel=null;
function unload(){
  clearTimeout(clickTimer);
  if(beforePanel)view=beforePanel;
  beforePanel=null;

  selected=-1;focusCase="";
  $("panel").hidden=true;
  document.body.classList.remove("inspect");
}
function navigate(i,route,mode){
  flushViewport();
  unload();
  page=i;path=route;system=mode;
  build();chrome();drawCards();
  restoreCamera();remember();
}
function enter(i){
  const c=cards[i];
  if(!canOpen(c)){inspect(i,1);return}
  navigate(page<0?i:page,page<0?[]:[...path,c.n.id],true);
}
function back(){
  if(selected>=0)closePanel();
  else if(path.length)navigate(page,path.slice(0,-1),true);
  else if(page>=0)navigate(-1,[],false);
  else if(system)navigate(-1,[],false);
}
function closePanel(){
  if(beforePanel)view=beforePanel;
  beforePanel=null;
  selected=-1;focusCase="";
  $("panel").hidden=true;
  document.body.classList.remove("inspect");
  drawCards();paint();remember();
}
function inspect(i,t=0,k=""){
  const c=cards[i];
  if(!c)return;
  flushViewport();
  if(selected<0)beforePanel={...view};
  selected=i;tab=t;focusCase=k;
  $("panel").hidden=false;
  document.body.classList.add("inspect");
  drawCards();panel();remember();
  const {x,y,z}=view;
  if(c.x*z+x<10||c.y*z+y<74||(c.x+c.w)*z+x>stage.clientWidth-10||
      (c.y+c.h)*z+y>stage.clientHeight-85||z<.6)
    center(c.x+c.w/2,c.y+c.h/2,clamp(Math.min(Math.max(1,z),(stage.clientHeight-180)/c.h,(stage.clientWidth-30)/c.w),.15,2));
  else paint();
}
function field(name,value){
  return `<div class="label">${esc(name)}</div><p>${esc(value||"未记录")}</p>`;
}
function gallery(photos){
  return `<div class="gallery">${photos.filter(p=>image(p.src)).map(p=>
    btn("photo","",`<img class="thumb" src="${image(p.src)}" alt="${esc(p.label)}">${esc(p.label)}`)).join("")}</div>`;
}
function report(c,r){
  const checks=(r.checks||[]).map(([s,name,msg])=>`<div class="check"><div class="row">${badge(s)} <b>${esc(name)}</b></div><p>${esc(msg)}</p></div>`).join("");
  const raw=r.details?`<details><summary>原始证据</summary><pre>${esc(JSON.stringify(r.details,null,2))}</pre></details>`:"";
  let table="";
  if(r.cols)table=`<div class="table"><table>${[r.cols,...(r.rows||[])].map(line=>"<tr>"+line.map(v=>"<td>"+esc(v)+"</td>").join("")+"</tr>").join("")}</table></div>`;
  return `<div class="meta">${badge(r.status)} ${dateSafe(r.at)} ${r.seconds!=null?esc(r.seconds)+" s":""}</div>`+
    field("输入与操作",r.input)+field("当时预期",r.criteria)+field("实际结果",r.headline)+checks+
    table+gallery(r.photos||[])+raw;
}
const dateSafe=at=>esc(date(at));
function testList(c){
  const rows=c.matches.slice().sort((a,b)=>["fail","blocked","stale","partial","unverified","pass"].indexOf(a[1].status)-
    ["fail","blocked","stale","partial","unverified","pass"].indexOf(b[1].status));
  if(!rows.length)return '<p class="caution">这个节点还没有关联用例，行为未验证。</p>';
  const main=focusCase||rows[0][0];
  return Object.entries(lanes).map(([lane,title])=>{
    const items=rows.filter(([,c])=>c.lane===lane);
    if(!items.length)return "";
    return '<h3 class="section">'+title+' · '+items.length+'</h3>'+items.map(([k,a])=>{
    const r=a.history[0];
    const warnings=[...a.alerts,...a.hits];
    return `<details ${k===main?"open":""} data-case="${esc(k)}"><summary class="spread">
      <span>${esc(a.name)}</span><span class="row">${laneBadge(a)}${icon("right")}</span></summary>
      <div class="content">${a.layer?`<div class="meta">${esc(a.platform)} 验证范围 · ${esc(a.layer)}</div>`:""}
      ${warnings.length?`<div class="caution">${a.triage?triageLabels[a.triage]:lane==="impact"?"仅命中共享文件，先核对影响":"需复测"} · ${esc(warnings.join("、"))}</div>`:""}
      ${a.triage?field("分流依据",data.selection.items[k].proof.join("\n")):""}
      ${page>=0&&r?field("本步骤 · "+(a.status==="stale"?"旧记录":"检查结果"),r.observations?.[c.n.id]?.[1]||"无单独的步骤证据，以下为整条用例结果。"):""}
      ${r&&a.expect!==r.criteria?field("现在的预期",a.expect):""}
      ${r?report(a,r):field("输入与操作",a.input)+field("预期结果",a.expect)+field("实际结果","尚未运行")}
      ${a.steps.length?field("涉及步骤",flat(flow[a.node].logic).filter(n=>a.steps.includes(n.id)).map(n=>n.name).join("、")):""}
      </div></details>`;
  }).join("");
  }).join("");
}
function logic(c){
  const nodes=page<0?c.n.logic:graph();
  if(!nodes?.length)return '<p class="caution">还没有条件或分支定义，不能从测试标题推断业务逻辑。</p>';
  const rows=page<0?nodes:[c.n];
  return btn("logic",c.i,icon("logic")+(canOpen(c)?"在画布展开流程":"查看所在流程"),"","primary wide")+
    rows.map(n=>`<div class="box"><b>${esc(n.name)}</b><p>${esc(n.desc)}</p>
      ${(n.next||[]).map(([id,label])=>`<p>${esc(label||"下一步")} → ${esc(nodes.find(a=>a.id===id)?.name)}</p>`).join("")}</div>`).join("");
}
function eventHtml(e){
  return `<div class="box"><div class="meta">${dateSafe(e.at)} · 需求变更</div><b>${esc(e.title)}</b>${field("调整前",e.before)}${field("调整后",e.after)}</div>`;
}
function historyHtml(c){
  const i=page<0?c.i:page;
  const events=(data.events||[]).filter(e=>e.node===i).map(e=>[e.at,eventHtml(e)]);
  for(const [,a] of c.matches)for(const r of a.history){
    events.push([r.at,`<details><summary><div class="spread">${esc(a.name)} ${badge(r.status)}</div>
       <small>${dateSafe(r.at)} · 用例记录 · R${esc(r.revision)}</small></summary><div class="content">${report(a,r)}
       ${Object.entries(r.versions).map(([repo,sha])=>field(repo,sha)).join("")}</div></details>`]);
  }
  return activity(flow[i])+events.sort((a,b)=>Date.parse(b[0])-Date.parse(a[0])).map(e=>e[1]).join("")||'<p class="note">暂无历史记录。</p>';
}
function linksHtml(c){
  const seen=new Set(), links=[];
  for(const [,a] of c.matches)for(const r of a.history)for(const l of r.links||[]){
    const id=JSON.stringify([l.repo,l.path,l.line,l.sha,l.prs]);
    if(seen.has(id))continue;
    seen.add(id);
    const url=/^[\w.-]+\/[\w.-]+$/.test(l.slug)?"https://github.com/"+l.slug:"";
    const anchor=(suffix,s)=>url?`<a href="${esc(url+suffix)}" target="_blank" rel="noreferrer">${esc(s)}</a>`:esc(s);
    const path=l.path+(l.line?":"+l.line:"");
    links.push(`<div class="box"><div class="meta">${esc(l.repo)} · ${dateSafe(l.at)} · ${l.source==="github"?"GitHub":"本地追溯"}</div>
      <b>${l.prs.map(n=>anchor("/pull/"+Number(n),"#"+n)).join(" ")||"未确认 PR"}</b>
      <p>${esc(l.subject||"")}</p>
      ${l.line?anchor("/blob/"+encodeURIComponent(l.sha)+"/"+l.path.split("/").map(encodeURIComponent).join("/")+"#L"+Number(l.line),path):esc(path)}
      <p class="note">${esc(l.commit?.slice(0,12))}</p></div>`);
  }
  const delivery=deliveryLinks(c.matches);
  return delivery+(links.length?'<p class="note">按各次实测版本追溯关键行，不能证明已经部署。</p>'+links.join(""):
    delivery?"":'<p class="note">'+(data.demo?"演示项目未连接 GitHub，不生成虚构 PR。":"暂无已登记的交付或代码来源。")+'</p>');
}
function panel(){
  const c=cards[selected], parent=page<0?c.n:flow[page];
  $("panel").innerHTML=`<div class="panelhead">
    <div class="spread"><div class="row"><h2>${esc(c.n.name)}</h2>${badge(c.status)}</div>
    ${btn("close","",icon("cross"),"关闭详情")}</div>
    <p class="note">${esc(c.n.desc||parent.name)}</p>
    <nav>${titles.map((t,i)=>btn("tab",i,t+(i===0?" "+c.matches.length:""),"",tab===i?"active":"")).join("")}</nav></div>
    <div class="panelbody">
      ${tab===0?reviewBar(parent)+documentText(c.n):""}
      ${page<0&&parent.hits.length?`<details class="caution"><summary>流程关联文件 · ${parent.hits.length}（按用例核对）</summary>${esc(parent.hits.join("、"))}</details>`:""}
      ${[testList,logic,historyHtml,linksHtml][tab](c)}
      ${tab===0&&canOpen(c)?btn("enter",c.i,icon("logic")+"展开逻辑流程","","wide active"):""}
      ${tab===0&&previewOf(c.n)?btn("photo","",`${icon("expand")} 放大${esc(previewLabel(c.n))}<img hidden src="${previewOf(c.n)}" alt="${esc(c.n.name)}">`,"","wide"):""}
    </div>`;
  const target=[...$("panel").querySelectorAll("[data-case]")].find(d=>d.dataset.case===focusCase);
  if(target)target.scrollIntoView({block:"nearest"});
}
function dialog(title,content,cls=""){
  modal.className=cls;
  modal.innerHTML=`<div class="spread"><h2>${esc(title)}</h2>${btn("dismiss","",icon("cross"),"关闭")}</div>${content}`;
  if(!modal.open)modal.showModal();
}
function changes(){
  const files=xs=>xs.map(f=>`<p>${esc(f)}</p>`).join("");
  const events=[...(data.events||[])].sort((a,b)=>Date.parse(b.at)-Date.parse(a.at));
  const sources=Object.entries(data.scans).map(([k,v])=>`<details><summary>${esc(k)} · ${v.files.length} 个文件</summary>
    <div class="content">${field("跟踪版本",v.ref)}${field("远端",v.remote)}
    ${v.unknown?"比对不完整":""}${v.detached?"当前检出分支未计入":""}${files(v.files)}</div></details>`);
  dialog("变更记录",`<p class="note">${esc(data.note)}</p>${events.map(e=>
    eventHtml(e)+btn("goto",e.node,esc(flow[e.node]?.name)+icon("right"))).join("")}
    <h3 class="label">代码变化 · ${changed} 个文件</h3>
    ${sources.join("")||"<p>未关联代码仓库</p>"}
    ${cases.filter(([,a])=>a.alerts.length||a.hits.length).map(([k,a])=>
       btn("case",k,esc(a.name)+" · 需复测"+icon("right"))).join("")}
    <details><summary>未归类 · ${data.unmapped.length}</summary>${files(data.unmapped)}</details>`);
}
function help(){
  dialog("操作指南",`<p class="note">${esc(data.note)}</p>
    ${[["平移","拖动空白处，或按住空格拖动。H 切换抓手，V 返回选择。"],
       ["缩放","滚轮或双指捏合，以指针为中心缩放。F 适应画布，1 回到 100%。"],
       ["布局","拖动节点自由摆放，点击右下角小地图定位。本地服务自动将布局保存到 SQLite。离线文件只供预览。"],
       ["逐层查看","点击页面查看用例，双击节点展开逻辑。点击路径或按 Esc 逐层返回。"],
       ["定位","⌘ / Ctrl + K 搜索任意页面、判断或用例。"],
       ["状态含义","通过只涵盖已关联用例。未验证、部分验证和待复测均需复核。"]]
      .map(([n,t])=>field(n,t)).join("")}`);
}
function search(group="all"){
  const all=group==="all", targets=all?allSearch():[];
  function add(name,detail,s,action){targets.push({name,detail,s,action})}
  const list=group==="bad"?problems:group==="pending"?pending:cases;
  if(!all)for(const [k,c] of list)add(c.name,flow[c.node].name+" / "+c.expect,c.lane==="impact"?"impact":c.status,()=>goCase(k));
  dialog(all?"搜索画布":group==="bad"?"异常用例":group==="pending"?"待核用例":"全部用例",
    '<input id="query" placeholder="搜索名称或业务描述…" aria-label="搜索"><div id="results"></div>');
  function filter(){
    const term=$("query").value.trim().toLowerCase();
    $("results").innerHTML=targets.map((t,i)=>(t.text||(t.name+" "+t.detail).toLowerCase()).includes(term)?
      btn("found",i,`<span>${esc(t.name)}<small>${esc(t.detail)}</small></span>${badge(t.s)}`,"","result"):"").join("")||'<p class="note">暂无匹配项</p>';
  }
  modal.choose=i=>targets[i].action();
  $("query").oninput=filter;
  $("query").onkeydown=e=>{if(e.key==="Enter")$("results").querySelector("button")?.click()};
  filter();$("query").focus();
}
function goCase(k){
  if(!data.cases[k])return;
  lookup.value="";filterTree();if(!wide.matches)drawer(false);
  navigate(-1,[],false);inspect(data.cases[k].node,0,k);
}
function reset(){
  if(live&&!window.confirm("恢复当前这一层的默认位置与缩放？其他层保持不变。"))return;
  if(selected>=0)closePanel();
  for(const k of layout.keys())if(JSON.parse(k)[0]===graphKey())layout.delete(k);
  build();drawCards();fit();persist(true);
}
let suppress=false,clickTimer;
document.addEventListener("click",e=>{
  if(suppress){suppress=false;return}
  const el=e.target.closest("[data-op]");
  if(!el){
    const node=e.target.closest(".node");
    if(node){
      clearTimeout(clickTimer);
      const idx=+node.dataset.i;
      if(e.detail===2&&canOpen(cards[idx]))enter(idx);
      else if(e.detail===1&&canOpen(cards[idx]))clickTimer=setTimeout(()=>inspect(idx),220);
      else inspect(idx);
    }
    else if(e.target===stage&&selected>=0)closePanel();
    return;
  }
  clearTimeout(clickTimer);
  const {op:a,key:k}=el.dataset,i=Number(k);
  if(["plus","minus","one","fit"].includes(a)){
    if(selected>=0)closePanel();
    deferViewport();
  }
  switch(a){
    default:workspaceAction(a,k,i);break;
    case "mode":
      if(i&&page<0&&selected>=0&&canOpen(cards[selected]))enter(selected);
      else navigate(-1,[],!!i);
      break;
    case "retryLayout":sendLayout();break;
    case "reloadLayout":location.reload();break;
    case "hand":hand=!!i;chrome();break;
    case "plus":zoom(view.z*1.25);break;
    case "minus":zoom(view.z/1.25);break;
    case "one":zoom(1);break;
    case "fit":fit();break;
    case "reset":reset();break;
    case "inspect":inspect(i);break;
    case "enter":enter(i);break;
    case "logic":canOpen(cards[i])?enter(i):closePanel();break;
    case "tab":tab=i;panel();remember();break;
    case "close":closePanel();break;
    case "depth":navigate(i<0?-1:page,i<0?[]:path.slice(0,i),i>=0);break;
    case "help":help();break;
    case "group":search(k==="all"?"cases":k);break;
    case "search":search();break;
    case "changes":changes();break;
    case "dismiss":modal.close();break;
    case "found":modal.close();modal.choose(i);break;
    case "goto":modal.close();navigate(-1,[],false);inspect(i,2);break;
    case "case":modal.close();goCase(k);break;
    case "photo":{
      const pic=el.querySelector("img");
      dialog(pic.alt,`<img class="zoomimage" alt="${esc(pic.alt)}" src="${image(pic.src)}">`,"picture");
    }
  }
});
const pointers=new Map();
let drag=null,pinch=null;
function fingers(){
  const [a,b]=[...pointers.values()];
  return {x:(a.x+b.x)/2,y:(a.y+b.y)/2,d:Math.max(1,Math.hypot(a.x-b.x,a.y-b.y))};
}
stage.addEventListener("wheel",e=>{
  if(e.target.closest(".float"))return;
  e.preventDefault();
  deferViewport();
  const r=stage.getBoundingClientRect();
  if(Math.abs(e.deltaX)>Math.abs(e.deltaY)&&!e.ctrlKey){
    view.x-=e.deltaX;view.y-=e.deltaY;paint();
  }else zoom(view.z*Math.exp(-e.deltaY*(e.ctrlKey ? .009 : e.deltaMode ? .04 : .002)),e.clientX-r.left,e.clientY-r.top);
  movedViewport();
},{passive:false});
stage.addEventListener("pointerdown",e=>{
  suppress=false;
  if(e.target.closest("#mini")){
    const r=$("mini").querySelector("svg").getBoundingClientRect();
    const {left,top,scale}=miniBox;
    center((e.clientX-r.left-left)/scale,(e.clientY-r.top-top)/scale,view.z);
    movedViewport();persist();
    return;
  }
  if(e.target.closest(".float")||e.button>1)return;
  const r=stage.getBoundingClientRect();
  flushViewport();
  pointers.set(e.pointerId,{x:e.clientX-r.left,y:e.clientY-r.top});
  if(pointers.size===2){
    if(drag?.moved)persist();
    pinch=fingers();drag=null;suppress=true;
    for(const id of pointers.keys())stage.setPointerCapture(id);
    return;
  }
  const el=e.target.closest(".node");
  const c=el&&!hand&&!space&&!e.button?cards[+el.dataset.i]:null;
  drag={id:e.pointerId,x:e.clientX,y:e.clientY,c,el,left:c?c.x:view.x,top:c?c.y:view.y};
});
window.addEventListener("pointermove",e=>{
  if(!pointers.has(e.pointerId))return;
  const r=stage.getBoundingClientRect();
  pointers.set(e.pointerId,{x:e.clientX-r.left,y:e.clientY-r.top});
  if(pointers.size===2&&pinch){
    const f=fingers();
    zoom(view.z*f.d/pinch.d,pinch.x,pinch.y);
    view.x+=f.x-pinch.x;view.y+=f.y-pinch.y;pinch=f;paint();movedViewport();
    return;
  }
  if(!drag||drag.id!==e.pointerId)return;
  const {x,y,c,el,left,top}=drag,dx=e.clientX-x,dy=e.clientY-y;
  if(!drag.moved&&Math.hypot(dx,dy)<5)return;
  if(!drag.moved){
    stage.setPointerCapture(e.pointerId);stage.classList.add("grabbing");
    drag.moved=true;suppress=true;
  }
  if(c){
    c.x=left+dx/view.z;c.y=top+dy/view.z;
    el.style.left=c.x+"px";el.style.top=c.y+"px";
    drawLines();minimap();
  }else{view.x=left+dx;view.y=top+dy;paint();movedViewport()}
});
function endDrag(e){
  if(!pointers.delete(e.pointerId))return;
  if(drag?.moved||pinch)persist();
  drag=null;pinch=null;stage.classList.remove("grabbing");
  setTimeout(()=>{suppress=false},0);
}
window.addEventListener("pointerup",endDrag);
window.addEventListener("pointercancel",endDrag);
window.addEventListener("keydown",e=>{
  if(modal.open||e.target.closest("input,textarea"))return;
  if(e.metaKey||e.ctrlKey){
    if(e.key.toLowerCase()==="k"){e.preventDefault();search()}
    return;
  }
  const n=e.target.closest(".node");
  if(n&&e.key==="Enter"&&!e.target.closest("button")){inspect(+n.dataset.i);return}
  if(e.code==="Space"&&!e.target.closest("button,summary")){
    e.preventDefault();space=true;stage.classList.add("hand");return;
  }
  if(["f","1","+","=","-"].includes(e.key.toLowerCase())){
    if(selected>=0)closePanel();
    deferViewport();
  }
  switch(e.key.toLowerCase()){
    case "escape":back();break;
    case "h":hand=true;chrome();break;
    case "v":hand=false;chrome();break;
    case "f":fit();break;
    case "1":zoom(1);break;
    case "+":case "=":zoom(view.z*1.25);break;
    case "-":zoom(view.z/1.25);break;
    case "?":help();break;
  }
});
function releaseSpace(){space=false;stage.classList.toggle("hand",hand)}
window.addEventListener("keyup",e=>{if(e.code==="Space")releaseSpace()});
window.addEventListener("blur",()=>{if(drag?.moved||pinch)persist();releaseSpace();pointers.clear();drag=pinch=null;stage.classList.remove("grabbing")});
window.addEventListener("resize",()=>{
  if(!cards.length)return;
  chrome();
  if(selected<0)restoreCamera();
  else paint();
});
window.addEventListener("pagehide",()=>{
  if(drag?.moved||pinch)persist();
  flushViewport();saveNavigation();
});
if(location.protocol==="http:"){
  setInterval(async()=>{
    try{
      const response=await fetch("version",{cache:"no-store"});
      const v=await response.text();
      if(!response.ok||v==="error")throw Error();
      if(v!==version&&!modal.open&&!drag&&!pinch&&!queue.length&&!saveTimer){saveNavigation();location.reload()}
      else if(!data.demo)$("source").textContent="本地同步";
    }catch{$("source").textContent="同步中断"}
  },2500);
}
