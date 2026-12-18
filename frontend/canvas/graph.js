function status(rows,step){
  const values=rows.map(([,c])=>{
    if(c.lane==="todo")return "unverified";
    if(!step||c.status==="stale"||c.failedRun||!c.history.length)return c.status;
    const obs=c.history[0].observations?.[step.id];
    if(!obs)return "unverified";
    if(["manual","retained"].includes(c.status)&&obs[0]==="pass")return c.status;
    return obs[0]==="warn"?"partial":obs[0];
  });
  for(const s of ["fail","blocked","stale"]) if(values.includes(s)) return s;
  if(values.includes("retained")&&values.every(v=>["retained","manual","pass"].includes(v)))return "retained";
  if(values.includes("manual")&&values.every(v=>v==="manual"||v==="pass"))return "manual";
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
            status:page<0?n.status:status(matches,n)};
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
    btn("group","pending",`<i class="dot" style="color:#d39a34"></i>初验与复验 ${pending.length}`);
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
