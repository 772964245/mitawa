// The selection is advisory. Opening it must never accept a case or select an edition.
const planLabels={must:"必测",related:"关联回归",candidate:"候选复测",expand:"扩大验证",
  routine:"常规检查",reuse:"沿用建议",blocked:"受阻",todo:"待推进"};
$("lanes").insertAdjacentHTML("afterend",btn("selection","",icon("tests")+"开发回归"+icon("right"),"查看选测理由与历史对照","planLink"));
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
  const retained=new Set(saved?[]:cases.filter(([,c])=>c.status==="retained").map(([k])=>k));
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
  dialog("开发回归",'<nav class="planTabs">'+tabs+'</nav><p class="note">'+
    esc([p.label||"本地选测建议","R"+p.revision,p.assisted?"含 Codex 建议":"本地规则",p.at&&date(p.at)].filter(Boolean).join(" · "))+
    '</p>'+(stale?'<p class="caution">快照已变化，请重新评估。此清单仅供追溯。</p>':"")+
    '<div class="planStats">'+stats(total,"选中测试")+stats(saved?p.counts.reuse||0:[...deferred].filter(k=>!queued.has(k)).length,saved?"建议沿用":"暂不复测")+
    stats(p.counts.blocked||0,"受阻")+stats(p.unknown.length,"未归类")+'</div>'+
    (saved?"":'<p class="note">沿用验收保留上次实测证据。由 Codex 补测，无需逐项重新验收。</p>'+scopeControls(p))+triageView(p)+
    '<p class="note">'+(saved?"此清单保留生成时的选测范围。":p.triage?"选测清单供 Codex 跑测试。测试失败或标准改变才需重新验收。":"文件命中用于选测，不会直接要求重新验收。")+
    (p.ignored?.length?"已按项目规则过滤 "+p.ignored.length+" 个文件，显式依赖仍生效。":"")+
    (p.remote?"已请求远端比对，查看各仓库结果。":"未查询远端。")+'</p>'+
    (p.ignored?.length?'<details><summary>查看忽略路径</summary>'+field("已过滤普通匹配",p.ignored.join("、"))+'</details>':"")+
    (p.unknown.length?field("未归类 · 先核对影响",p.unknown.join("、")):"")+
    (p.sample.length?list("建议抽查",p.sample):"")+comparison+
    '<div class="planGroups">'+btn("planFilter","selected","选中测试 "+total)+(retained.size?btn("planFilter","retained","沿用验收 "+retained.size):"")+btn("planFilter","","全部 "+rows.length)+groups+'</div>'+
    '<div class="planRows"></div>',"planDialog");
  const start=modal.querySelector(".queueScope"), cancel=modal.querySelector(".cancelScope");
  if(start)start.onclick=()=>requestScope(modal.querySelector(".scopeBar select").value);
  if(cancel)cancel.onclick=()=>requestScope("");
  const order=Object.keys(planLabels);
  rows.sort((a,b)=>order.indexOf(a[1].action)-order.indexOf(b[1].action));
  modal.filterPlan=id=>{
    modal.querySelectorAll("[data-op=planFilter]").forEach(b=>b.classList.toggle("active",b.dataset.key===id));
    modal.querySelector(".planRows").innerHTML=rows.filter(([k,r])=>id==="selected"?queued.has(k):id==="retained"?retained.has(k):!id||r.action===id).map(([k,r])=>
      '<details><summary><span class="planTag">'+esc(tag(k,r))+'</span>'+esc(r.name)+'</summary><div class="content">'+
      (saved?"":field("关联测试",data.cases[k]?.tests?.join("\n")||"由 Codex 补查对应测试"))+
      (retained.has(k)?btn("case",k,"查看原验收"):"")+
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
