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
