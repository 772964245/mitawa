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
       btn("case",k,esc(a.name)+" · "+laneBadge(a)+icon("right"))).join("")}
    <details><summary>未归类 · ${data.unmapped.length}</summary>${files(data.unmapped)}</details>`);
}
function help(){
  dialog("操作指南",`<p class="note">${esc(data.note)}</p>
    ${[["平移","拖动空白处，或按住空格拖动。H 切换抓手，V 返回选择。"],
       ["缩放","滚轮或双指捏合，以指针为中心缩放。F 适应画布，1 回到 100%。"],
       ["布局","拖动节点自由摆放，点击右下角小地图定位。本地服务自动将布局保存到 SQLite。离线文件只供预览。"],
       ["逐层查看","点击页面查看用例，双击节点展开逻辑。点击路径或按 Esc 逐层返回。"],
       ["定位","⌘ / Ctrl + K 搜索任意页面、判断或用例。"],
       ["状态含义","失败或标准变化需要重新验收。文件变化只影响选测。沿用验收保留上次实测版本，补测见开发回归。人工验收保留原记录。"]]
      .map(([n,t])=>field(n,t)).join("")}`);
}
function search(group="all"){
  const all=group==="all", targets=all?allSearch():[];
  function add(name,detail,s,action){targets.push({name,detail,s,action})}
  const list=group==="bad"?problems:group==="pending"?pending:cases;
  if(!all)for(const [k,c] of list)add(c.name,flow[c.node].name+" / "+c.expect,c.status,()=>goCase(k));
  dialog(all?"搜索画布":group==="bad"?"异常用例":group==="pending"?"初验与复验":"全部用例",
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
