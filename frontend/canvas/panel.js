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
  const rows=c.matches.slice().sort((a,b)=>["fail","blocked","stale","partial","unverified","retained","manual","pass"].indexOf(a[1].status)-
    ["fail","blocked","stale","partial","unverified","retained","manual","pass"].indexOf(b[1].status));
  if(!rows.length)return '<p class="caution">这个节点还没有关联用例，行为未验证。</p>';
  const main=focusCase||rows[0][0];
  return Object.entries(lanes).map(([lane,title])=>{
    const items=rows.filter(([,c])=>c.lane===lane);
    if(!items.length)return "";
    return '<h3 class="section">'+title+' · '+items.length+'</h3>'+items.map(([k,a])=>{
    const r=a.failedRun?a.history.find(row=>row.run===a.failedRun):a.history[0];
    const retained=a.retainedRun&&a.history.find(row=>row.run===a.retainedRun);
    const human=a.manualRun&&a.history.find(row=>row.run===a.manualRun);
    const reason=a.criteriaChanged?"验收标准已变":a.testedWorktree?"已核对当前本地改动":a.unchangedInputs?"关联文件内容未变":a.status==="manual"?"保留人工决定":a.status==="retained"?"沿用原验收，当前版本尚未补测通过":"相关变动";
    const warnings=[...a.alerts,...a.hits];
    return `<details ${k===main?"open":""} data-case="${esc(k)}"><summary class="spread">
      <span>${esc(a.name)}</span><span class="row">${laneBadge(a)}${icon("right")}</span></summary>
      <div class="content">${a.layer?`<div class="meta">${esc(a.platform)} 验证范围 · ${esc(a.layer)}</div>`:""}
      ${warnings.length?`<details><summary>开发回归 · ${reason}</summary>${esc(warnings.join("、"))}</details>`:""}
      ${retained?field("沿用验收 · "+date(retained.at),Object.values(retained.versions).map(v=>v.slice(0,12)).join(" / ")+" · "+retained.headline):""}
      ${human?field("人工验收 · "+date(human.at),human.headline):""}
      ${a.status==="manual"&&a.assessment?.state==="waiting"?field("自动化测试","尚无对应的实测结果"):""}
      ${a.triage?field("分流依据",data.selection.items[k].proof.join("\n")):""}
      ${page>=0&&r?field("本步骤 · "+(a.status==="stale"||a.status==="retained"?"旧记录":"检查结果"),r.observations?.[c.n.id]?.[1]||"无单独的步骤证据，以下为整条用例结果。"):""}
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
      ${tab===3&&page<0&&parent.hits.length?`<details class="caution"><summary>流程关联文件 · ${parent.hits.length}</summary>${esc(parent.hits.join("、"))}</details>`:""}
      ${[testList,logic,historyHtml,linksHtml][tab](c)}
      ${tab===0&&canOpen(c)?btn("enter",c.i,icon("logic")+"展开逻辑流程","","wide active"):""}
      ${tab===0&&previewOf(c.n)?btn("photo","",`${icon("expand")} 放大${esc(previewLabel(c.n))}<img hidden src="${previewOf(c.n)}" alt="${esc(c.n.name)}">`,"","wide"):""}
    </div>`;
  const target=[...$("panel").querySelectorAll("[data-case]")].find(d=>d.dataset.case===focusCase);
  if(target)target.scrollIntoView({block:"nearest"});
}
