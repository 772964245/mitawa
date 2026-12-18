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
