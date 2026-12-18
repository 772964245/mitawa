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
const triageLabels={reuse:"沿用旧证据",retest:"Codex 补测",merge:"合并后核验",process:"流程纠偏"};
function triageView(p){
  if(!p.triage)return "";
  return '<section class="triage"><h3>复测分流</h3><p class="note">沿用保留原实测版本。抽查失败会暂停同组沿用。</p>'+
    ["retest","reuse","merge","process"].map(type=>{
      const keys=p.triage[type];
      if(!keys.length)return "";
      return '<details><summary>'+triageLabels[type]+' · '+keys.length+'</summary>'+
        keys.map(k=>{
          const row=p.items[k];
          return '<details class="proof"><summary>'+esc(row.name)+' · '+esc(k)+'</summary>'+
            field("分流依据",row.proof.join("\n"))+field("原实测",date(row.at)+" · "+row.run)+
            field("原版本 → 目标",Object.entries(row.base).map(([repo,v])=>
              repo+" "+v.slice(0,10)+" → "+(row.target[repo]||"").slice(0,10)).join("\n"))+'</details>';
        }).join("")+'</details>';
    }).join("")+'</section>';
}
function laneBadge(c){
  if(c.lane==="verify"&&c.status==="stale"&&["fail","blocked"].includes(c.history[0]?.status))
    return badge(c.history[0].status);
  if(c.triage&&c.lane==="impact")return '<span class="status impact">'+triageLabels[c.triage]+'</span>';
  if(c.requested)return '<span class="status warn">手动复测</span>';
  if(c.lane==="verify"&&c.status==="pass")return '<span class="status warn">待复测</span>';
  if(c.lane==="impact")return badge("impact");
  return c.lane==="todo"?'<span class="status warn">'+phases[c.phase]+'</span>':badge(c.status);
}
const lanes={todo:"待推进",verify:"待验证",impact:data.selection?.triage?"分流依据":"影响待核",accepted:"已验收"};
function laneView(key){
  if(key==="impact"&&data.selection?.triage)return dialog("分流依据",triageView(data.selection));
  const list=cases.filter(([,c])=>c.lane===key);
  const action={review:"你选定版本",planned:"Agent 开发",building:"Agent 开发中",ready:"Agent 验证"};
  const body=flow.map((n,i)=>{
    const set=list.filter(([,c])=>c.node===i);
    if(!set.length)return "";
    const grouped=key==="impact";
    const files=[...new Set(set.flatMap(([,c])=>c.hits))];
    const title=esc(n.name)+' · '+set.length;
    return (grouped?'<details><summary>'+title+'</summary><div class="content">'+
      field("命中共享文件",files.join("、")):'<h3 class="section">'+title+'</h3>')+set.map(([k,c])=>
      btn("case",k,'<span>'+esc(c.name)+'<small>'+esc([c.platform,grouped?"核对影响":key==="accepted"?"查看证据":action[c.phase]].filter(Boolean).join(" · "))+
        '</small></span>'+laneBadge(c),"","result")).join("")+(grouped?"</div></details>":"");
  }).join("");
  const note=key==="impact"?'<p class="note">上次通过，仅命中共享文件。按流程核对影响，确认受影响后复测。不计入日常复测，旧证据不自动转为通过。</p>':"";
  const files=new Map();
  if(key==="impact")for(const [,c] of list)for(const path of c.hits)files.set(path,(files.get(path)||0)+1);
  const summary=files.size?'<details><summary>共享文件 · '+files.size+'</summary><div class="content">'+
    [...files].sort((a,b)=>b[1]-a[1]).map(([file,n])=>'<p class="spread">'+esc(file)+'<b>'+n+' 项</b></p>').join("")+
    '<p class="note">同一用例可命中多个文件，数量不累加。</p></div></details>':"";
  dialog(lanes[key]+" · "+list.length,note+summary+(body||'<p class="note">暂无事项</p>'));
}
$("lanes").innerHTML=Object.entries(lanes).map(([k,title])=>btn("lane",k,
  '<i class="signal '+k+'"></i>'+title+'<small>'+(k==="impact"&&data.selection?.triage?"查看":cases.filter(([,c])=>c.lane===k).length)+'</small>')).join("");
$("bin").innerHTML=icon("history")+"回收站 <small>"+archived.length+"</small>";
$("bin").onclick=()=>dialog("回收站",archived.map((entry,i)=>'<div class="box"><div class="spread"><b>'+
  esc(entry.n.name)+'</b>'+btn("restore",i,"恢复","","active")+'</div><p>已暂停 · '+entry.n.reviewState.versions.length+
  ' 个版本</p>'+btn("archived",i,"查看版本与记录")+'</div>').join("")||'<p class="note">回收站为空</p>');

function reviewBar(n){
  const r=n.reviewState;
  if(!r)return "";
  const pending=r.pending.length+r.removed.length;
  const state=!r.selected?"待评审":r.documentChanged?"规格原文已变更，请重新确认":pending?"有 "+pending+" 项需复核":"已选定 V"+r.selected;
  return '<div class="reviewBar"><b>'+state+'</b>'+btn("versions",flow.indexOf(n),"版本与方案 "+icon("right"))+'</div>';
}
function activity(n){
  return n.reviewState?.log.map(l=>'<p class="event">'+esc(new Date(l.at).toLocaleString())+' · V'+l.edition+
      ' · '+esc(reviewLabels[l.action])+'</p>'+
      (l.changes?'<details><summary>查看改动</summary><div class="content">'+l.changes.map(text=>'<p>'+esc(text)+'</p>').join("")+'</div></details>':"")).join("")||"";
}
function documentText(n){
  return (n.policy?field("范围与规则",n.policy):"")+(n.decisions?field("待决定",n.decisions):"")+
    (n.document?'<details><summary>完整文档 · '+esc(n.source||"本地规格")+'</summary><div class="content"><p>'+
      esc(n.document)+'</p></div></details>':"");
}
let viewing=null;
function versions(n,entries){
  viewing={n,entries};
  edition(n.reviewState.ticket.editionId);
}
async function edition(v){
  const ctx=viewing,{n,entries}=ctx,r=n.reviewState;
  ctx.version=v;
  const draft=r.ticket.editionId;
  const buttons=r.versions.map(num=>btn("edition",num,"V"+num+(num===r.selected?" · 开发版":num===draft?" · 当前":""),"",num===v?"active":"")).join("");
  dialog(n.name.replace(/ V\d+$/, ""),'<nav class="editions">'+buttons+'</nav><div id="editionBody">正在读取…</div>',"review");
  try{
    const part=v===draft?{page:n,cases:entries}:await (await fetch("preview?page="+encodeURIComponent(n.id)+"&edition="+v)).json();
    if(ctx!==viewing||ctx.version!==v||!$("editionBody"))return;
    const p=part.page,rows=Object.entries(part.cases);
    const old=Object.keys(entries);
    const summary=rows.filter(([k,c])=>entries[k]?.expect!==c.expect||entries[k]?.input!==c.input).length+
      old.filter(k=>!Object.hasOwn(part.cases,k)).length;
    const img=previewOf(p);
    const canApprove=v!==r.selected||r.pending.length||r.removed.length;
    const actions=live&&!r.trashed?'<div class="reviewActions">'+
      (canApprove?btn("confirmVersion",v,"确认按 V"+v+" 开发","","primary"):"<b>已确认此版</b>")+
      (v===draft?btn("fork","","另存为新版本"):"")+btn("trash","","移入回收站","","danger")+'</div>':"";
    $("editionBody").innerHTML='<p class="note">'+(r.trashed?"回收站 · 只读":v===draft?
      "修改默认留在本版。选定开发版不会将用例标记为通过。":"对照当前草稿 · "+summary+" 条用例有差异")+'</p>'+
      '<div class="box"><h3>'+esc(p.name)+'</h3><p>'+esc(p.desc)+'</p>'+documentText(p)+'</div>'+
      (img?gallery([{label:previewLabel(p),src:img}]):"")+
      '<details><summary>方案逻辑</summary><div class="content">'+flat(p.logic).map(t=>field(t.name,t.desc)).join("")+'</div></details>'+
      '<details><summary>用例与预期 · '+rows.length+'</summary><div class="content">'+rows.map(([k,c])=>
        '<h3>'+esc(c.name)+'</h3>'+field("输入",c.input)+field("预期",c.expect)+
        (c.history?.length?c.history.map(run=>report(c,run)+run.links.map(link=>
          '<p>'+esc(link.path)+' · '+esc((link.prs||[]).map(pr=>"#"+pr).join(", "))+'</p>').join("")).join(""):"")).join("")+'</div></details>'+
      '<details><summary>修改与确认记录</summary><div class="content">'+activity(n)+'</div></details>'+actions;
  }catch{if($("editionBody"))$("editionBody").textContent="无法读取该版本，请刷新。"}
}
async function decide(n,action,edition){
  const prompts={approve:"确认按 V"+edition+" 开发？此操作只确认本版需求范围。",
    trash:"整条需求和所有版本将暂停并移入回收站。保留进度与证据，不撤销代码或 PR。",
    restore:"恢复到原项目？复核后才能继续开发。",fork:"将当前草稿另存为新版本？普通修改可以留在当前版本。"};
  if(!live||!confirm(prompts[action]))return;
  flushViewport();
  while(sending)await new Promise(resolve=>setTimeout(resolve,30));
  if(queue.length||conflict)return dialog("布局未保存","请先处理布局冲突。");
  try{
    const res=await fetch("review",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({...n.reviewState.ticket,action,edition})});
    if(!res.ok)throw Error();
    modal.close();saveNavigation();await navSaving;location.reload();
  }catch{dialog("没有更新","项目或版本可能已变化，请刷新后重新核对。")}
}
function workspaceAction(a,k,i){
  switch(a){
    case "project":modal.project(i);break;
    case "recap":openRecap();break;
    case "selection":showPlan(k==="saved");break;
    case "planFilter":modal.filterPlan(k);break;
    case "lane":laneView(k);break;
    case "fold":if(expanded.has(k))expanded.delete(k);else expanded.add(k);drawTree();remember();break;
    case "locate":locate(targets[i]);break;
    case "home":if(!wide.matches)drawer(false);navigate(-1,[],false);fit();break;
    case "platform":{
      const idx=selected, detail=tab, key=focusCase;
      flushViewport();platform=k;navigate(-1,[],false);
      if(idx>=0)inspect(idx,detail,key);
      break;
    }
    case "versions":versions(flow[i],Object.fromEntries(byPage(i)));break;
    case "archived":versions(archived[i].n,archived[i].entries);break;
    case "edition":edition(i);break;
    case "confirmVersion":decide(viewing.n,"approve",i);break;
    case "fork":case "trash":decide(viewing.n,a);break;
    case "restore":decide(archived[i].n,a);break;
  }
}


// The selection is advisory. Opening it must never accept a case or select an edition.
const planLabels={must:"必测",related:"关联回归",candidate:"候选复测",expand:"扩大验证",
  routine:"常规检查",reuse:"沿用建议",blocked:"受阻",todo:"待推进"};
$("lanes").insertAdjacentHTML("afterend",btn("selection","",icon("tests")+"增量验收"+icon("right"),"查看选测理由与历史对照","planLink"));
function scopeControls(p){
  const manual=p.manual;
  const count=id=>Object.values(p.items).filter(r=>r.phase==="ready"&&(id==="*"||r.page===id)).length;
  const option=(id,title)=>'<option value="'+esc(id)+'">'+esc(title)+' · '+count(id)+'</option>';
  const entries=data.flow.filter(page=>count(page.id)).map(page=>option(page.id,page.name));
  const pending=manual&&(manual.stale||manual.pending.length);
  const title=manual?.scope==="*"?"整个项目":data.flow.find(page=>page.id===manual?.scope)?.name;
  return (manual?'<p class="note">'+esc(title||"上次范围")+" · "+
    (manual.stale?"版本或工作区已改变，手动清单已暂停":"手动复测剩余 "+manual.pending.length+" 项")+"</p>":"")+
    (live&&entries.length?'<div class="scopeBar"><select aria-label="复测范围" '+(p.dirty?"disabled":"")+'>'+
    entries.join("")+option("*","整个项目")+'</select><button class="queueScope" '+(p.dirty?"disabled":"")+'>生成复测清单</button>'+
    (pending?'<button class="cancelScope">取消手动复测</button>':"")+'</div>'+
    '<p class="note">'+(p.dirty?"请先固定代码版本并清理工作区。":"仅追加待验证用例，由 Codex 按清单执行。不会自动运行或改写旧结果。")+'</p>':"");
}
async function requestScope(scope){
  const plan=data.selection;
  const title=modal.querySelector(".scopeBar select").selectedOptions[0].textContent;
  if(!confirm(scope?"为「"+title+"」生成复测清单？将替换之前的手动范围，保留日常必测。":"取消手动清单？日常必测和历史证据都会保留。"))return;
  try{
    const response=await fetch("retest",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({workspace:data.workspace,snapshot:plan.snapshot,scope})});
    if(!response.ok)throw Error();
    location.reload();
  }catch{notice("清单未更新，请刷新核对项目和代码版本");}
}
function showPlan(saved=false){
  const p=saved?data.frozen:data.selection;
  const diff=p.comparison,rows=Object.entries(p.items);
  const title=k=>p.items[k]?.name||k;
  const namesOf=keys=>keys.map(title).join("、")||"无";
  const versions=v=>Object.entries(v).map(([k,sha])=>k+" "+sha.slice(0,10)).join(" / ")||"暂无";
  const list=(name,keys)=>field(name,namesOf(keys));
  const stats=(value,label)=>'<div><strong>'+value+'</strong><span>'+label+'</span></div>';
  const total=p.selected.length;
  const queued=new Set(p.selected), deferred=new Set(p.deferred||[]);
  const pending=new Set(p.manual?.stale?[]:p.manual?.pending||[]);
  const tag=(k,r)=>pending.has(k)?"手动复测":r.triage?triageLabels[r.triage]:deferred.has(k)?"待核":planLabels[r.action];
  const stale=saved&&!p.replay&&p.snapshot!==data.selection.snapshot;
  const tabs=btn("selection","", "当前工作区","",saved?"":"active")+
    (data.frozen?btn("selection","saved",data.frozen.replay?"历史回放":"冻结清单","",saved?"active":""):"");
  const comparison=diff?'<details class="planCompare"><summary>对照结果 · 重合 '+diff.matched.length+
    '　多选 '+diff.extra.length+'　漏选 '+diff.missed.length+'</summary><div class="content">'+
    list("漏选的参考场景",diff.missed)+list("额外选择",diff.extra)+list("漏选的失败",diff.missedFailures)+
    list("没有明确实测结论",diff.unresolved)+
    '<p>对照中检出 '+diff.failures.length+' 条失败。缺少失败样本时不能推断漏测率为零。</p></div></details>':"";
  const groups=Object.entries(planLabels).filter(([id])=>p.counts[id]).map(([id,text])=>
    btn("planFilter",id,esc(text)+" "+p.counts[id])).join("");
  dialog("增量验收",'<nav class="planTabs">'+tabs+'</nav><p class="note">'+
    esc([p.label||"本地选测建议","R"+p.revision,p.assisted?"含 Codex 建议":"本地规则",p.at&&date(p.at)].filter(Boolean).join(" · "))+
    '</p>'+(stale?'<p class="caution">快照已变化，请重新评估。此清单仅供追溯。</p>':"")+
    '<div class="planStats">'+stats(total,"专项复测")+stats(saved?p.counts.reuse||0:[...deferred].filter(k=>!queued.has(k)).length,saved?"建议沿用":"暂不复测")+
    stats(p.counts.blocked||0,"受阻")+stats(p.unknown.length,"未归类")+'</div>'+
    (saved?"":scopeControls(p))+triageView(p)+
    '<p class="note">'+(saved?"此清单保留生成时的选测范围。":p.triage?"Codex 处理补测和抽查，沿用不生成新通过记录。":"仅共享文件命中时先核对影响，未归类文件单列。")+
    (p.ignored?.length?"已按项目规则过滤 "+p.ignored.length+" 个文件，显式依赖仍生效。":"")+
    (p.remote?"已请求远端比对，查看各仓库结果。":"未查询远端。")+'</p>'+
    (p.ignored?.length?'<details><summary>查看忽略路径</summary>'+field("已过滤普通匹配",p.ignored.join("、"))+'</details>':"")+
    (p.unknown.length?field("未归类 · 先核对影响",p.unknown.join("、")):"")+
    (p.sample.length?list("建议抽查",p.sample):"")+comparison+
    '<div class="planGroups">'+btn("planFilter","selected","本次复测 "+total)+btn("planFilter","","全部 "+rows.length)+groups+'</div>'+
    '<div class="planRows"></div>',"planDialog");
  const start=modal.querySelector(".queueScope"), cancel=modal.querySelector(".cancelScope");
  if(start)start.onclick=()=>requestScope(modal.querySelector(".scopeBar select").value);
  if(cancel)cancel.onclick=()=>requestScope("");
  const order=Object.keys(planLabels);
  rows.sort((a,b)=>order.indexOf(a[1].action)-order.indexOf(b[1].action));
  modal.filterPlan=id=>{
    modal.querySelectorAll("[data-op=planFilter]").forEach(b=>b.classList.toggle("active",b.dataset.key===id));
    modal.querySelector(".planRows").innerHTML=rows.filter(([k,r])=>id==="selected"?queued.has(k):!id||r.action===id).map(([k,r])=>
      '<details><summary><span class="planTag">'+esc(tag(k,r))+'</span>'+esc(r.name)+'</summary><div class="content">'+
      (r.proof?field("分流依据",r.proof.join("\n")):"")+field("本地判断 · "+planLabels[r.local],r.reasons.join("\n"))+
      (r.advice?field("Codex 建议 · "+planLabels[r.advice.action],r.advice.reason):"")+
      field("上次实测",names[r.previous]+" "+date(r.at)+" · "+versions(r.base))+
      field("目标提交",versions(r.target)+(p.dirty?" · 含工作区差异":""))+
      (diff?field("对照实测",names[diff.outcomes[k]]||"暂无对应证据"):"")+
      '<small>'+esc(k)+'</small></div></details>').join("");
  };
  modal.filterPlan(!saved&&(total||p.triage)?"selected":"");
  modal.scrollTop=0;
}
