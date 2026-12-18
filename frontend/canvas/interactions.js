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
      if(v!==version&&modal.open&&modal.classList.contains("insight"))projectInsight.changed();
      if(v!==version&&!modal.open&&!drag&&!pinch&&!queue.length&&!saveTimer){saveNavigation();location.reload()}
      else if(!data.demo)$("source").textContent="本地同步";
    }catch{$("source").textContent="同步中断"}
  },2500);
}
