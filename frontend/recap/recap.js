// Read-only views. Keep the canvas, search, zoom and selection mounted underneath.
const pullRoles={feature:"首次交付",fix:"修复",change:"行为变更",tested:"验证版本",mention:"报告提及 · 未核实"};
function githubLink(slug,path,label){
  return /^[\w-]+\/[\w.-]+$/.test(slug)?
    '<a target="_blank" rel="noreferrer" href="https://github.com/'+esc(slug+path)+'">'+esc(label)+'</a>':esc(label);
}
function deliveryLinks(matches){
  const groups=new Map();
  for(const [,c] of matches)for(const p of c.pulls||[]){
    const id=p.slug+"#"+p.pr;
    if(!groups.has(id))groups.set(id,{...p,roles:new Set(),versions:new Set()});
    const group=groups.get(id);
    group.roles.add(p.role);
    if(p.role==="tested")group.versions.add(p.sha.slice(0,10));
  }
  if(!groups.size)return "";
  return '<h3 class="section">交付与验证</h3>'+Array.from(groups.values()).sort((a,b)=>a.pr-b.pr).map(p=>{
    const roles=Object.keys(pullRoles).filter(r=>p.roles.has(r)&&r!=="mention").map(r=>pullRoles[r]);
    const mentions=matches.flatMap(([,c])=>c.pulls||[]).filter(x=>x.slug===p.slug&&x.pr===p.pr&&x.role==="mention");
    if(mentions.length)roles.push("未核实的引用 "+[...new Set(mentions.map(x=>x.sha?.slice(0,8)))].join(" / "));
    return '<div class="box"><b>'+githubLink(p.slug,"/pull/"+p.pr,p.slug+"#"+p.pr)+'</b><p>'+
      esc(roles.join(" · "))+'</p><small>'+esc([...p.versions].join(" / "))+'</small></div>';
  }).join("")+'<p class="note">验证版本只说明在该提交上跑过用例。代码行最初来源另列。</p>';
}

$("lanes").insertAdjacentHTML("afterend",btn("recap","",icon("history")+"交付回顾"+icon("right"),"交付回顾","recapLink"));

const recapNames={...names,waiting:"等待实测"};
function recapEvidence(item){
  const c=data.cases[item.case], records=c.history;
  const r=records.find(x=>x.run===item.run), human=records.find(x=>x.run===item.manual);
  const title=recapNames[item.state]||"未验证";
  const prior=item.base&&records.find(x=>x.run===item.base);
  const old=prior?field("基线记录 · "+names[prior.status]+" · "+date(prior.at),prior.headline):"";
  const priorDecision=human?field("人工决定 · "+date(human.at),human.headline):"";
  const proof=r?field("输入与操作",r.input)+field("当时预期",r.criteria)+field("实际结果",r.headline)+
    field("实测版本",Object.entries(r.versions).map(([k,v])=>k+" "+v.slice(0,12)).join(" · ")+" · "+date(r.at))+
    (r.checks||[]).map(([s,name,v])=>field((names[s]||s)+" · "+name,v)).join("")+
    gallery(r.photos||[]):field("预期",c.expect)+field("证据缺口","没有匹配该版本的实测记录");
  const replay=r?.details?.replay, plan=data.frozen?.id===replay?data.frozen:data.replays[replay];
  const compare=replay&&plan?.id===replay?plan.comparison:null;
  const trace=compare?field("历史回放 · 未重跑业务用例","建议 "+plan.selected.length+" 条，命中参考 "+compare.matched.length+
    " 条，多选 "+compare.extra.length+" 条，漏选 "+compare.missed.length+" 条。"+
    (compare.failures.length?"检出失败 "+compare.failures.length+" 条。":"无真实失败样本，不能推断漏测率为零。"))+
    '<details><summary>查看逐条选择理由</summary>'+Object.values(plan.items).map(row=>
      field(row.name+" · "+planLabels[row.action],row.reasons.concat(row.advice?.reason||[]).join(" · "))).join("")+'</details>':"";
  const edition=r?.ticket?.editionId;
  return '<div class="recapProof"><b>'+esc(c.name)+'</b> · '+esc(c.platform||"未分端")+
    (edition?" · V"+Number(edition):"")+" · "+esc(title)+
    old+priorDecision+proof+trace+
    '<details><summary>关联 PR 与代码来源</summary>'+linksHtml({matches:[[item.case,c]]})+'</details>'+
    '<button class="handoff">预览给 Codex 的说明</button><div class="copyArea" hidden></div></div>';
}

// Only stable IDs and status labels go on the clipboard, never log or report text.
function recapHandoff(item){
  const c=data.cases[item.case], pageNode=flow[c.node], run=c.history.find(x=>x.run===item.run);
  const id=s=>typeof s==="string"&&/^[a-zA-Z0-9_.-]{1,80}$/.test(s)?s:"待核";
  return ["请只读核对 Mitawa 中这一项，先检查工作区和快照是否仍匹配。",
    "工作区 "+id(data.workspace)+" · R"+data.revision+" · 快照 "+version.slice(0,12),
    "页面 "+id(pageNode.id)+" · 用例 "+id(item.case)+" · 步骤 "+c.steps.map(id).join(", "),
    "原要求见用例预期，实际结论为"+recapNames[item.state]+"。"+
      (run?"请核对 "+date(run.at)+" 的记录，提交 "+Object.values(run.versions).map(id).join(", ")+"。":"尚缺对应版本的实测。"),
    "核对实际行为和原要求的差异、缺少的证据及下一步。"].join("\n");
}
function wireProof(box,item){
  box.querySelector(".handoff").onclick=()=>{
    const area=box.querySelector(".copyArea");
    area.hidden=false;
    area.innerHTML='<textarea readonly aria-label="交给 Codex 的摘要"></textarea><button>复制给 Codex</button>';
    const text=area.querySelector("textarea"), copy=area.querySelector("button");
    text.value=recapHandoff(item);
    copy.onclick=async()=>{
      try{await navigator.clipboard.writeText(text.value);copy.textContent="已复制"}
      catch{text.select();copy.textContent="请手动复制选中文字"}
    };
    text.scrollIntoView({block:"nearest"});
  };
}
function openRecap(){
  const repos=Object.keys(data.recap), controls=[], risk={fail:0,partial:1,stale:2,blocked:3,unverified:4,waiting:5};
  let repo=repos.find(k=>data.recap[k].length>1)||repos[0], from,to,local;
  function reset(){
    to=(data.recap[repo]||[]).length-1;
    from=Math.max(0,to-2);local=to<1;
  }
  function evidence(item,body,cls=""){
    const id=controls.push(item)-1;
    return '<details class="recapRow '+cls+'" data-proof="'+id+'"><summary>'+body+'</summary></details>';
  }
  function row(item){
    const c=data.cases[item.case],r=c.history.find(x=>x.run===item.run);
    return evidence(item,'<span class="recapState '+esc(item.state)+'">'+esc(recapNames[item.state])+'</span><b>'+
      esc(c.name)+'</b><span>'+esc(r?.headline||"缺少当前证据")+'</span><em>查看证据 ›</em>');
  }
  function issues(items){
    const sorted=items.slice().sort((a,b)=>risk[a.state]-risk[b.state]);
    return sorted.slice(0,3).map(row).join("")+(sorted.length>3?
      '<details><summary>其余 '+(sorted.length-3)+' 项</summary>'+sorted.slice(3).map(row).join("")+'</details>':"");
  }
  function changes(p,points){
    return p.changes.map(item=>{
      const c=data.cases[item.case], r=c.history.find(x=>x.run===item.run);
      const kind=r?.details?.replay&&item.state==="pass"?"历史回放":(item.manual===r?.run?"人工确认":recapNames[item.state]);
      const before=points[from].results[item.case];
      const prior=c.history.find(x=>x.run===before);
      return evidence({...item,base:before},'<span><b>'+esc(item.intent)+'</b><small>'+esc(flow[c.node].name)+' · #'+p.pr+'</small></span>'+
        '<span>'+esc(r?.headline||"尚无匹配的验证结果")+
        (r?.details?.replay?'<small>历史对照 · 展开查看样本限制</small>':"")+
        '</span><em>'+esc(prior?names[prior.status]+" → "+kind:kind)+' ›</em>',"change");
    }).join("")||'<p class="note">#'+p.pr+' 缺少行为映射，需核对范围。</p>';
  }
  function stage(p){
    const ci=p.ci,manual=p.counts.manual||0;
    const count=(p.counts.pass||0)+(p.counts.waiting||0);
    return '<div class="recapProgress"><b>'+githubLink(p.slug,"/pull/"+p.pr,"#"+p.pr+" · 合并记录")+'</b><span>'+
      (ci?githubLink(p.slug,"/actions/runs/"+ci.run,"主线 CI "+(ci.result==="success"?"通过":"失败")):"主线 CI 未核实")+
      '</span><span title="'+esc(p.installed||"")+'">'+(p.installed?"本机版本已核对":"部署未核实")+
      '</span><span>已接受 '+count+' · 人工记录 '+manual+'</span></div>';
  }
  function render(){
    controls.length=0;
    const points=data.recap[repo]||[], selected=points.slice(from+1,to+1), target=points[to];
    const relevant=cases.filter(([,c])=>!c.repos.length||c.repos.includes(repo));
    const scans=Object.entries(data.scans).filter(([k])=>k.startsWith(repo+"@")).map(([,s])=>s);
    const files=[...new Set(scans.flatMap(s=>s.files))].filter(Boolean);
    const dirty=[...new Set(scans.flatMap(s=>s.dirty||[]))];
    const outside=[...new Set(data.unmapped.filter(k=>k.startsWith(repo+"@")).map(k=>k.slice(k.indexOf("/")+1)))];
    const work=relevant.filter(([,c])=>c.lane!=="todo").map(([key,c])=>{
      const a=c.assessment||{case:key,state:"unverified"};
      return {...a,state:c.status,run:c.failedRun||c.retainedRun||a.run,manual:c.manualRun||a.manual};
    });
    const pending=relevant.filter(([,c])=>c.lane==="todo");
    const gaps=local?work.filter(x=>!["pass","manual","retained"].includes(x.state)):target.gaps;
    const opts=(arr,sel)=>arr.map((t,i)=>'<option value="'+i+'" '+(i===sel?"selected":"")+'>'+esc(t)+'</option>').join("");
    const labels=points.map(p=>"#"+p.pr+" · "+p.sha.slice(0,8));
    let html='<div class="recapBar"><select aria-label="仓库">'+opts(repos.length?repos:["当前项目"],repos.indexOf(repo))+'</select>'+
      (points.length>1?'<button class="'+(local?"":"active")+'">已登记交付</button>':"")+
      '<button class="'+(local?"active":"")+'">当前工作区</button>'+
      (local?"":'<select aria-label="基线">'+opts(labels.slice(0,to),from)+'</select> → <select aria-label="目标">'+
        opts(labels.slice(1),to-1)+'</select>')+'</div>';
    html+='<p class="note">'+esc(data.title)+" · R"+data.revision+" · "+esc(platform.toUpperCase())+" 视图 · 各端证据分列 · "+
      (scans.length&&scans.every(s=>s.remote==="已查询")?"已查询远端":"远端未核实")+
      (local?" · 本地 "+esc(scans[0]?.ref?.slice(0,10)||"未知"):" · 历史快照，不含当前工作区改动")+'</p>';
    const warnings=[...data.recapWarnings];
    if(scans.some(s=>s.unknown||s.detached))warnings.push("存在未能比对的仓库或分支");
    if(dirty.length)warnings.push("当前未提交 "+dirty.length+" 个文件");
    if(outside.length)warnings.push("当前未归类 "+outside.length+" 项 · "+outside.slice(0,3).join("、"));
    if(points.length<2)warnings.push("缺少可比的交付基线，仅显示现状");
    if(warnings.length)html+='<p class="recapAlert">'+esc(warnings.join(" · "))+'</p>';
    if(gaps.length)html+='<h3>需要留意 · '+gaps.length+'</h3>'+issues(gaps);
    else html+='<p class="note">当前没有单列异常。补测清单见开发回归。</p>';
    if(local){
      const retained=work.filter(x=>x.state==="retained");
      if(retained.length)html+='<details><summary>沿用原验收 · '+retained.length+
        ' · 保留原实测版本</summary>'+retained.map(row).join("")+'</details>';
      if(files.length)html+='<details><summary>本地差异 · '+files.length+' 个文件，影响待核</summary>'+
        field("各用例基线的差异并集",files.join("、"))+field("未提交",[...new Set(scans.flatMap(s=>s.dirty||[]))].join("、")||"未发现")+'</details>';
      if(pending.length)html+='<details><summary>待推进 · '+pending.length+'</summary>'+
        pending.map(([,c])=>field(c.name,phases[c.phase]||c.phase)).join("")+'</details>';
      const manual=work.filter(x=>x.state==="manual");
      if(manual.length)html+='<details><summary>人工已验收 · '+manual.length+'</summary>'+manual.map(row).join("")+'</details>';
      const passed=work.filter(x=>x.state==="pass");
      html+='<details><summary>已有通过记录 · '+passed.length+'</summary>'+passed.map(row).join("")+'</details>';
    }else{
      html+='<h3>行为变化</h3><div class="recapTitles"><span>当初的要求</span><span>实际记录</span><span>核对依据</span></div>'+
        selected.map(p=>changes(p,points)).join("")+'<h3>交付进度</h3>'+selected.map(stage).join("")+
        '<p class="note">提醒按目标版本统计，阶段分别取各自的回执。人工接受不替代客观实测。</p>';
    }
    dialog("交付回顾",html,"recapDialog");
    modal.scrollTop=0;
    const [r,a,b]=modal.querySelectorAll("select");
    r.onchange=()=>{repo=repos[+r.value];reset();render()};
    if(a)a.onchange=()=>{from=+a.value;render()};
    if(b)b.onchange=()=>{to=+b.value+1;from=Math.min(from,to-1);render()};
    const buttons=modal.querySelectorAll(".recapBar button");
    buttons[buttons.length-1].onclick=()=>{local=true;render()};
    if(buttons.length===2)buttons[0].onclick=()=>{local=false;render()};
    for(const box of modal.querySelectorAll("[data-proof]")){
      box.ontoggle=()=>{
        if(!box.isConnected||!box.open||box.querySelector(".recapProof"))return;
        const item=controls[+box.dataset.proof];
        box.insertAdjacentHTML("beforeend",recapEvidence(item));
        wireProof(box,item);
      };
    }
  }
  reset();render();
}
