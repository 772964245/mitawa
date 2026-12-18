// The URL binds this tab to one registered workspace. Never switch a shared server pointer.
const wide = matchMedia("(min-width: 1051px)");
let platform=userView.platform || "web";
const expanded=new Set(userView.expanded||[]);
let navSerial=userView.serial, navSaving=null, nextNav=null, started=false;
const library=$("library"), tree=$("tree"), lookup=$("lookup");
const phases={review:"待评审", planned:"待开发", building:"开发中", ready:"待验证"};
const reviewLabels={draft:"建立草稿", edit:"更新草稿", approve:"确认开发版", fork:"另存版本",
  trash:"移入回收站",restore:"恢复待复核",building:"开始开发",ready:"提交验证"};
const desktopIcon='<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="2" y="3" width="20" height="14" rx="2"/><path d="M12 17v4M7 21h10"/></svg>';
function previewOf(n){
  if(n.previews)return image(n.previews[platform]?.src);
  return platform==="web"?image(n.image):"";
}
function previewLabel(n){
  if(!n.previews)return "旧图 · 平台待确认";
  return (platform==="web"?"Web":"H5")+" · "+(n.previews[platform]?.label||"草图");
}
function canvasWidth(){return innerWidth-(wide.matches&&!library.hidden?library.offsetWidth:0)}
function navState(){
  return {platform,expanded:[...expanded],closed:wide.matches&&library.hidden,scope:scope(),
          selected:cards[selected]?.n.id,tab,focusCase};
}
function remember(){
  if(!started||!live)return;
  nextNav=navState();
  if(!navSaving)navSaving=flushNav();
}
async function flushNav(){
  try{
    while(nextNav){
      const state=nextNav;nextNav=null;
      const r=await fetch("navigation",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({workspace:data.workspace,serial:navSerial,state}),keepalive:true});
      if(!r.ok)throw Error();
      navSerial=Number(await r.text());
    }
  }catch{notice("目录状态未保存，请刷新后重试","reloadLayout")}
  finally{navSaving=null}
}
function drawer(open){
  library.hidden=!open;
  document.body.classList.toggle("showLibrary",open);
  $("drawer").setAttribute("aria-expanded",String(open));
  if(started&&wide.matches){
    if(selected<0)restoreCamera();else inspect(selected,tab,focusCase);
    remember();
  }
}
$("drawer").innerHTML=icon("layers");
$("drawer").onclick=()=>drawer(library.hidden);
wide.onchange=()=>drawer(wide.matches);
drawer(wide.matches&&!userView.closed);
$("switcher").innerHTML='<span>'+esc(data.title)+'</span>'+icon("right");
$("switcher").onclick=async()=>{
  if(!live)return notice("离线快照不支持切换项目");
  try{
    const response=await fetch("projects");
    const projects=await response.json();
    dialog("切换项目",projects.map((p,i)=>btn("project",i,
      '<span>'+esc(p.title)+'</span>'+(p.id===data.workspace?'当前项目':icon("right")),"","result")).join("")+
      '<p class="note">这里只显示已登记的本地工作区。可在 Codex 中让 Mitawa 登记其他项目。</p>');
    modal.project=async i=>{
      const p=projects[i];
      if(p.id===data.workspace)return modal.close();
      try{
        const test=await fetch(p.url+"board.json");
        if(!test.ok||(await test.json()).workspace!==p.id)throw Error();
        flushViewport();remember();await navSaving;
        while(sending)await new Promise(resolve=>setTimeout(resolve,30));
        if(conflict||queue.length)throw Error();
        location.assign(p.url);
      }catch{dialog("暂时无法切换","请检查目标项目和布局保存状态。当前画布已保留。")}
    };
  }catch{notice("项目列表不可用")}
};

const targets=[];
const folder=(n)=>n.module|| (n.reviewState?"需求管理":"产品流程");
function catalogue(){
  const groups=new Map();
  function branch(nodes,i,ancestors,labels){
    return nodes.map((n,index)=>{
      const product=i===null, owner=product?flow.indexOf(n):i;
      const id=JSON.stringify(product?[n.id]:[flow[owner].id,...ancestors,n.id]);
      const entry={id,n,owner,product,ancestors,labels:[...labels,n.name]};
      targets.push(entry);
      entry.num=targets.length-1;
      entry.children=branch((product?n.logic:n.children)||[],owner,
        product?[]:[...ancestors,n.id],entry.labels);
      return entry;
    });
  }
  for(const n of flow){
    const group=folder(n);
    if(!groups.has(group))groups.set(group,[]);
    groups.get(group).push(n);
  }
  return [...groups].map(([name,nodes])=>({id:"module:"+name,name,children:branch(nodes,null,[],[name])}));
}
const groups=catalogue();
function current(t){
  return t.product?(page===t.owner||(page<0&&selected===t.owner)):
    page===t.owner&&(cards[selected]?.n===t.n||path.includes(t.n.id));
}
function drawTree(reveal=false){
  function rows(items,depth){
    return items.map(t=>{
      const active=t.n?current(t):false;
      if(reveal&&(t.name?t.children.some(current):active&&
         (t.product?page>=0:path.includes(t.n.id))))expanded.add(t.id);
      const children=t.children.length>0,open=expanded.has(t.id);
      const label=esc(t.name||t.n.name);
      const toggle=children?btn("fold",t.id,icon("right"),open?"收起":"展开",open?"open":""):'<span class="spacer"></span>';
      const title=t.name?btn("fold",t.id,label):btn("locate",t.num,label,t.labels.join(" / "));
      return '<div class="twig '+(active?"here":"")+'" style="padding-left:'+depth*13+'px">'+toggle+title+'</div>'+
        (open?rows(t.children,depth+1):"");
    }).join("");
  }
  tree.innerHTML=btn("home","",icon("grid")+"全部流程 <small>"+flow.length+"</small>","","root")+
    rows(groups,0);
  if(reveal)Array.from(tree.querySelectorAll(".here")).at(-1)?.scrollIntoView({block:"nearest"});
}
function locate(t){
  lookup.value="";filterTree();
  if(!wide.matches)drawer(false);
  if(t.product){navigate(-1,[],false);inspect(t.owner)}
  else{
    navigate(t.owner,t.ancestors,true);
    inspect(cards.findIndex(c=>c.n.id===t.n.id));
  }
}
function filterTree(){
  const q=lookup.value.trim().toLowerCase();
  tree.hidden=$("lanes").hidden=!!q;
  $("matches").hidden=!q;
  if(!q)return;
  $("matches").innerHTML=allSearch().filter(t=>t.text.includes(q)).map(t=>
    btn(t.op,t.key,'<span>'+esc(t.name)+'<small>'+esc(t.detail)+'</small></span>',"","result")
  ).join("")||'<p class="note">暂无匹配项</p>';
}
function allSearch(){
  const result=targets.map(t=>({op:"locate",key:t.num,name:t.n.name,detail:t.labels.join(" / "),
    text:[...t.labels,t.n.desc,t.n.policy,t.n.document].join(" ").toLowerCase(),s:t.n.status,
    action:()=>locate(t)}));
  for(const [key,c] of cases){
    const pageNode=flow[c.node];
    const leaf=targets.filter(t=>!t.product&&t.owner===c.node&&c.steps.includes(t.n.id))
      .sort((a,b)=>b.labels.length-a.labels.length)[0];
    const detail=[...(leaf?.labels||[folder(pageNode),pageNode.name]),c.platform,c.name].filter(Boolean).join(" / ");
    result.push({op:"case",key,name:c.name,detail,s:c.lane==="impact"?"impact":c.status,
      text:[key,detail,c.input,c.expect,c.layer].join(" ").toLowerCase(),action:()=>goCase(key)});
  }
  return result;
}
lookup.oninput=filterTree;
lookup.onkeydown=e=>{
  if(e.key==="Enter")$("matches").querySelector("button")?.click();
  if(e.key==="Escape"){lookup.value="";filterTree()}
};
