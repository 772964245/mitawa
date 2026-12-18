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
  if(c.lane==="todo")return '<span class="status warn">'+phases[c.phase]+'</span>';
  if(["fail","blocked","stale"].includes(c.status))return badge(c.status);
  if(c.requested)return '<span class="status warn">手动复测</span>';
  return badge(c.status);
}
const lanes={todo:"待推进",verify:"待验证",accepted:"已验收"};
function laneView(key){
  const list=cases.filter(([,c])=>c.lane===key);
  const action={review:"你选定版本",planned:"Agent 开发",building:"Agent 开发中",ready:"待验证"};
  const body=flow.map((n,i)=>{
    const set=list.filter(([,c])=>c.node===i);
    if(!set.length)return "";
    return '<h3 class="section">'+esc(n.name)+' · '+set.length+'</h3>'+set.map(([k,c])=>
      btn("case",k,'<span>'+esc(c.name)+'<small>'+esc([c.platform,key==="accepted"?"查看证据":c.reaccept?"需重新验收":action[c.phase]].filter(Boolean).join(" · "))+
        '</small></span>'+laneBadge(c),"","result")).join("");
  }).join("");
  const reopen=list.filter(([,c])=>c.reaccept).length;
  const note=key==="verify"?'<p class="note">需重新验收 '+reopen+' 项（测试失败或标准变化）。首次验证、受阻和手动复测另列在本页。</p>':
    key==="accepted"?'<p class="note">沿用验收保留原实测时间和版本。补测由 Codex 跟进，见开发回归。</p>':"";
  dialog(lanes[key]+" · "+list.length,note+(body||'<p class="note">暂无事项</p>'));
}
$("lanes").innerHTML=Object.entries(lanes).map(([k,title])=>btn("lane",k,
  '<i class="signal '+k+'"></i>'+title+'<small>'+(cases.filter(([,c])=>c.lane===k).length)+'</small>')).join("");
$("bin").innerHTML=icon("history")+"回收站 <small>"+archived.length+"</small>";
$("bin").onclick=()=>dialog("回收站",archived.map((entry,i)=>'<div class="box"><div class="spread"><b>'+
  esc(entry.n.name)+'</b>'+btn("restore",i,"恢复","","active")+'</div><p>已暂停 · '+entry.n.reviewState.versions.length+
  ' 个版本</p>'+btn("archived",i,"查看版本与记录")+'</div>').join("")||'<p class="note">回收站为空</p>');
