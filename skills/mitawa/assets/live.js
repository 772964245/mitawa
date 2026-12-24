// The session key only travels to the loopback host in an authorization header.
const auth = {Authorization:'Bearer '+sessionStorage.getItem('mitawaToken')};
const phases = {
  idle:'等待提交', investigate:'调查现状', plan:'设计验收', queued:'已接收', edit:'执行中', ask:'分析中', answered:'已答复',
  checking:'本地检查', checked:'检查通过', untested:'业务未测', review:'独立复核',
  reviewed:'复核完成', failed:'检查未通过', repair:'自动返修', ready:'待你验收',
  accepted:'已验收', blocked:'需要处理', cancelled:'已停止', cancelling:'正在停止',
  interrupted:'上次中断'
};
let live, disconnected=false, sending=false, expanded=false, polling=false;
const tone = s => ['blocked','failed','interrupted'].includes(s)?'fail':
  ['checked','accepted','reviewed','answered'].includes(s)?'done':
  ['untested','ready','repair'].includes(s)?'amber':'';
function paintLive(){
  const target=$('#live');
  if(!live||disconnected){
    target.innerHTML=`<div class="card session">${disconnected?'连接已断开，正在重连。当前页面是上次快照。':'正在同步本机任务…'}</div>`;
    return;
  }
  const last=live.events.at(-1), job=live.jobs.at(-1), running=live.running;
  const stage=live.status;
  const stale=live.stale;
  const wait=live.pending&&!running&&!stale;
  const events=live.events.filter(r=>r.job===job?.id);
  const review=events.filter(r=>r.status==='reviewed').at(-1);
  const scope=live.scope.length?'本地文件候选 + 文档设计':'仅文档与设计';
  const notice=stale?'基线已变化，当前证据已过期。请核对后用新的状态目录启动。':
      (last?.text||'在「方案决策」中选择，或在「请 AI 分析」里保存修改意见，然后提交。');
  const results=stale?[]:events.filter(r=>r.results).at(-1)?.results||[];
  const steps=job?.action==='ask'?['接收','分析','答复']:
    job?.team?['接收','调查','验收设计','执行','检查','复核','验收']:['接收','执行','检查','复核','验收'];
  const step=job?.action==='ask'?(running?1:2):
      ({queued:0,edit:1,repair:1,checking:2,checked:2,untested:2,review:3,reviewed:3,ready:4,accepted:5})[stage];
  const n=stage==='investigate'?1:stage==='plan'?2:job?.team&&step>0?step+2:step;
  let actions=running?btn('停止任务',"sendLive('cancel')",'btn'):stale?'':
    (wait?btn('验收候选','confirmAcceptance()','btn primary'):'')+
    btn(I('sparkles',14)+(wait?'继续修改':'提交执行'),'confirmRun()',wait?'btn':'btn primary');
  const trail=live.events.slice().reverse().map(r=>{
    const item=live.jobs.find(j=>j.id===r.job);
    const input=r.status==='queued'&&item?
       [...Object.values(item.answers),...item.notes.map(v=>v.context+' · '+v.text)].join(' / '):'';
    const detail=r.results?.map(v=>v.id+' · '+v.actual).join(' / ')||input||r.refs?.join(' · ')||r.cases?.join(' · ');
    return `<div class="log"><time>${e(r.time)}</time><div>${pill(phases[r.status],tone(r.status))}　${e(r.text)}${detail?'<p>'+e(detail)+'</p>':''}</div></div>`
  }).join('');
  target.innerHTML=`<div class="card session">
    <div class="bt"><div class="tags"><strong>Codex</strong>${pill(stale?'基线过期':phases[stage],stale?'fail':tone(stage)+(running?' busy':''))}
    ${live.events.length?btn((expanded?'收起':'运行记录')+I('list-checks',15),'toggleTrail()','link'):''}</div><div class="tags">${actions}</div></div>
    ${n!==undefined&&!stale?'<div class="railSteps">'+steps.map((s,i)=>'<b class="'+(i<n?'past':i===n?'now':'muted')+'">'+(i<n?'✓ ':'')+s+'</b>').join('<i></i>')+'</div>':''}
    <p role="status">${e(notice)}</p>
    ${review&&stage==='ready'?'<p class="small">复核意见 · '+e(review.text)+'</p>':''}
    <div class="tags small">${e(scope)} · ${live.ci?'已配置项目检查':'业务用例未接入'} · 草稿 ${state.notes.length} 条
    ${job?' · 返修 '+job.repairs+'/2':''}${wait?' · 待验收版本 '+e(live.pending.slice(0,8)):''}</div>
    ${results.length?'<div class="tags mt">'+results.map(v=>pill(v.id+' '+(v.status==='pass'?'通过':'失败'),v.status)).join('')+'</div>':''}
    ${expanded?'<div id="trail">'+trail+'</div>':''}</div>`;
}
function toggleTrail(){expanded=!expanded;paintLive()}
function comparison(){
  if(!live.changes)return '';
  const lines=live.changes.text.map(v=>'<div class="rule"><b>'+e(v.label)+'</b><p class="old">改前 · '+e(v.before)+'</p><p class="new">改后 · '+e(v.after)+'</p></div>');
  if(live.changes.files.length)lines.push('<p class="rule">候选文件 · '+live.changes.files.map(e).join('、')+'</p>');
  return '<div class="changes">'+lines.join('')+'</div>';
}
let selected;
function confirmAcceptance(){
  selected=live.pending;
  modal('验收此候选版本',`<p class="mt">版本 ${e(live.pending.slice(0,8))} · ${live.ci?'仅以本次检查范围为准。':'本次仅验收文档和设计，未运行项目业务检查。'}</p><p>记录本地验收结果，保留原始文件。不会提交、合并或发布。</p>${comparison()}<div class="bt mt">${btn('返回','closeDlg()')}${btn('确认验收',"sendLive('accept')",'btn primary')}</div>`);
}
function confirmRun(){
  selected=live.serial;
  const choices=Object.entries(state.answers).map(([k,a])=>(D.choices[k]?.[0]||'')+' → '+a);
  const items=choices.concat(state.notes.map(n=>n.context+' · '+n.text));
  if(!items.length){go(5);toast('请先选择方案，或保存修改意见');return}
  modal('提交给 Codex',`<p class="mt">以下内容将与项目文字资料一并发送。执行后自动检查、复核，最多返修两轮。</p>
    <label class="teamMode"><input id="teamMode" type="checkbox" checked ${live.scope.length?'disabled':''}>协作交付</label>
    <p class="small">${live.scope.length?'文件候选必须经过调查和验收设计。':'小改动可取消勾选，保留执行、检查和独立复核。'} 完整流程通常调用 4 次 Codex，返修会增加调用。</p>
    <div class="feedback rule">${items.map(v=>'<p>'+e(v)+'</p>').join('')}</div>
    <p class="rule">${live.scope.length?'候选文件会一并发送 · '+live.scope.map(e).join('、'):'范围限于文档、提议流程与设计文案。'} 原始文件保持不变。</p>
    <div class="bt mt">${btn('返回修改','closeDlg()')}${btn('提交并执行',"sendLive('edit',state.notes)",'btn primary')}</div>`);
}
async function sendLive(action,notes=[]){
  if(sending||!live||disconnected){toast('请等待连接恢复');return}
  const req={base:live.base,serial:live.serial,action,notes,answers:state.answers,candidate:selected,team:action==='edit'&&!!$('#teamMode')?.checked};
  if(action==='edit'&&selected!==live.serial){closeDlg();toast('进度已变化，请重新提交');return}
  sending=true;
  try{
    const r=await fetch('/command',{method:'POST',headers:{...auth,'Content-Type':'application/json'},body:JSON.stringify(req)});
    const result=await r.json();
    if(!r.ok){alert(result.error||'任务未提交，请刷新');return}
    if(action==='edit'){
      state.notes=[];save();toast('已提交，进度会自动更新');
    }
    closeDlg();
  }catch{alert('提交状态未知，请检查运行记录，避免重复提交')}
  finally{sending=false;await syncLive()}
}
async function syncLive(){
  if(polling)return;
  polling=true;
  try{
    const r=await fetch('/state',{headers:{...auth,...(live?{'If-None-Match':live.tag}:{})}});
    if(r.status===304){if(disconnected){disconnected=false;paintLive()}return}
    if(!r.ok)throw Error();
    const next=await r.json();
    if(!live){
      if(state.base!==next.base||!Object.keys(state.answers).length)state.answers=next.answers;
      if(state.base&&state.base!==next.base)state.notes=[];
      state.base=next.base;
    }
    if(live&&live.base!==next.base){location.reload();return}
    live=next;disconnected=false;
    Object.assign(D,next.project);
    if(live.stale)D.checks=D.checks.map(v=>[...v.slice(0,3),'todo','基线已变更，需复验']);
    draw();
  }catch{disconnected=true;paintLive()}
  finally{polling=false}
}
draw();
syncLive();
setInterval(syncLive,1000);
