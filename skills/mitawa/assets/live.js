nav.push(['layers','团队协作']);
const stepLabels={waiting:'待接手',running:'进行中',done:'已交付',blocked:'受阻',held:'已暂停',repair:'需返修'};
let watchedJob='',showRoster=false;
function nameOf(id){return live.roster[id]?.[0]||id}
function statusPill(s){
  const c={running:'busy',done:'done',blocked:'fail',repair:'amber',held:'todo',waiting:'todo'};
  return pill(stepLabels[s]||s,c[s])
}
const methodNames={'brainstorming':'头脑风暴与规格','writing-plans':'实施计划',
  'systematic-debugging':'排查根因','test-driven-development':'测试驱动开发'};
const evidenceNames={spec:'规格',decision:'决定',plan:'步骤',checks:'验收',reproduction:'复现',cause:'根因',case:'用例',expected:'预期失败'};
function sessionCard(job){
  if(!job.sessions?.length)return '';
  const items=job.sessions.map(s=>{
    const label={waiting:'等待主会话',returned:'主会话回执',stopped:'已停止'}[s.state];
    const fields=Object.entries(s.evidence||{}).map(([k,v])=>'<p class="small">'+e(evidenceNames[k])+' · '+e(v)+'</p>').join('');
    return '<div class="rule"><div class="bt"><b>'+e(methodNames[s.skill])+'</b>'+pill(label,s.state==='returned'?'done':'amber')+'</div>'+
      (s.candidate?'<small>失败版本 '+e(s.candidate.slice(0,8))+'</small>':'')+fields+'</div>'
  }).join('');
  const tests=job.red?'<div class="rule"><b>检查器实测 · '+e(job.red.id)+'</b><p>'+pill('基线失败','amber')+' '+e(job.red.actual)+'</p>'+
    (job.green?'<p>'+pill('候选通过','done')+' '+e(job.green.candidate.slice(0,8))+' · '+e(job.green.actual)+'</p>':'<p>尚无通过复核的候选</p>')+'</div>':'';
  return '<div class="card pad sessionProof"><h2>Superpowers 交接</h2>'+items+tests+'</div>'
}
function crewBoard(){
  if(!live)return '';
  const jobs=live.jobs.slice().reverse();
  const job=jobs.find(j=>j.id===watchedJob)||jobs[0];
  const flow=job?.flow||[];
  const done=flow.filter(n=>n.state==='done').length;
  const byId=Object.fromEntries(flow.map(n=>[n.role,n]));
  const names=ids=>ids.map(id=>e(nameOf(id))).join('、');
  const list=Object.entries(live.roster).map(([id,[label,desc]],i)=>{
    const step=byId[id];
    return `<article class="card member"><div class="bt"><b>${e(label)}</b>${step?statusPill(step.state):pill(job?'本次未派':'可调度','todo')}</div><p>${e(desc)}</p></article>`
  }).join('');
  const panel=flow.map((s,i)=>{
    const from=s.needs||[];
    const to=flow.filter(n=>n.needs.includes(s.role)).map(n=>n.role);
    const holding=from.filter(r=>byId[r]?.state!=='done');
    const before=from.length?names(from):'你的提交';
    const after=to.length?names(to):'你';
    const text=s.summary|| (s.state==='held'?'上游未通过，已暂停':holding.length?'等待 '+names(holding)+' 交接':s.state==='waiting'?'等待调度':'');
    return `<div class="handoff ${e(s.state)}Step">
      <div class="seq">${s.state==='done'?I('check',15):i+1}</div>
      <div><div class="bt"><h3>${e(nameOf(s.role))} ${s.attempt?'<small>第 '+s.attempt+' 轮返修</small>':''}</h3>${statusPill(s.state)}</div>
      <p>${e(s.goal)}</p>${text?'<div class="conclusion">'+e(text)+'</div>':''}
      <div class="relay"><span>来自 · ${before}</span>${I('arrow-right',13)}<span>交给 · ${after}</span></div></div></div>`
  }).join('');
  const intent=job?[...Object.values(job.answers),...job.notes.map(r=>r.text)].join(' · ')||'本地变更巡检':'';
  return head('团队协作','主控按需求派发任务，检查程序核对每次交接。')+
    `<div class="bt teamTools"><div class="switch">${btn('本次分工','switchRoster(false)',!showRoster?'sel':'')}${btn('全部角色 · '+Object.keys(live.roster).length,'switchRoster(true)',showRoster?'sel':'')}</div>
    ${jobs.length?'<select aria-label="任务历史" onchange="pickJob(this.value)">'+jobs.map((j,i)=>'<option value="'+e(j.id)+'" '+(job===j?'selected':'')+'>'+(i?'':'最新 · ')+e(({ask:'问答',patrol:'巡检',edit:'交付'})[j.action])+' · '+e(j.id.slice(0,6))+'</option>').join('')+'</select>':''}</div>
    ${!flow.length?'<p class="card pad">提交后，这里会显示主控选中的角色、进度和每次交接。以下是可调度的团队。</p>':''}
    ${showRoster||!flow.length?'<div class="directory mt">'+list+'</div>':`<div class="layout"><div class="card pad">
      <div class="bt"><h2>角色交接</h2><strong class="purple">${done} / ${flow.length} 已交付</strong></div>
      <div class="rail"><i style="width:${100*done/flow.length}%"></i></div>${panel}</div>
      <div class="col"><div class="card pad"><h2>任务目标</h2><p class="mt">${e(intent)}</p>
      <div class="rule small">${flow.length} 个角色参与 · 返修 ${job.repairs} / 2</div></div>
      ${sessionCard(job)}<div class="card pad"><h2>未派角色</h2><p class="mt">${names(Object.keys(live.roster).filter(r=>!byId[r]))||'本次全部参与'}</p></div></div></div>`}`
}

function pickJob(id){watchedJob=id;draw()}
function switchRoster(flag){showRoster=flag;draw()}
function openCrew(){watchedJob='';showRoster=false;go(7)}
function confirmPatrol(){
  modal('巡检本地变更',`<p class="mt">将已配置的 ${live.watch} 个本地仓库最近各 10 条提交的标题、版本和文件名交给巡检员。不会拉取远端或修改项目。</p><div class="bt mt">${btn('取消','closeDlg()')}${btn('开始巡检',"sendLive('patrol')",'btn primary')}</div>`)
}
// The session key only travels to the loopback host in an authorization header.
const auth = {Authorization:'Bearer '+sessionStorage.getItem('mitawaToken')};
const phases = {
  session:'等待主会话',returned:'主会话已回复',red:'已复现预期失败',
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
  const scope=live.scope.length?'本地文件候选 + 文档与设计文案':'仅文档与设计文案';
  const notice=stale?'基线已变化，当前证据已过期。请核对后用新的状态目录启动。':
      stage==='session'?'等待 Codex 主会话处理「'+(methodNames[job?.sessions.at(-1)?.skill]||'交接')+'」。请在启动任务的会话中继续，或停止任务。':
      (last?.text||'在「方案决策」中选择，或在「请 AI 分析」里保存修改意见，然后提交。');
  const results=stale||live.moved?[]:events.filter(r=>r.results||r.status==='repair').at(-1)?.results||[];
  const flow=job?.flow||[];
  const done=flow.filter(s=>s.state==='done').length;
  const working=flow.find(s=>s.state==='running');
  const progress=flow.length?`<div class="tags liveChain">${flow.map(s=>'<span class="chain-'+e(s.state)+'">'+(s.state==='done'?'✓ ':'')+e(nameOf(s.role))+'</span>').join(' ')}<small>${done}/${flow.length} 已交付</small></div>`:'';
  let actions=running?btn('停止任务',"sendLive('cancel')",'btn'):stale?'':
    (wait?btn('验收候选','confirmAcceptance()','btn primary'):'')+
    btn(I('sparkles',14)+(wait?'继续修改':'提交执行'),'confirmRun()',wait?'btn':'btn primary');
  if(live.watch&&!running&&!stale)actions=btn(live.watch_changed?'发现新提交':'变更巡检','confirmPatrol()')+actions;
  const trail=live.events.slice().reverse().map(r=>{
    const item=live.jobs.find(j=>j.id===r.job);
    const input=r.status==='queued'&&item?
       [...Object.values(item.answers),...item.notes.map(v=>v.context+' · '+v.text)].join(' / '):'';
    const detail=r.affected?.map(v=>v.slice(0,8)).join(' · ')||r.results?.map(v=>v.id+' · '+v.actual).join(' / ')||input||r.refs?.join(' · ')||r.cases?.join(' · ');
    return `<div class="log"><time>${e(r.time)}</time><div>${pill(phases[r.status]||nameOf(r.status),tone(r.status))}　${e(r.text)}${detail?'<p>'+e(detail)+'</p>':''}</div></div>`
  }).join('');
  target.innerHTML=`<div class="card session">
    <div class="bt"><div class="tags"><strong>Codex</strong>${pill(stale?'基线过期':working?nameOf(working.role):phases[stage]||nameOf(stage),stale?'fail':tone(stage)+(running?' busy':''))}
    ${btn('团队协作'+I('arrow-up-right',15),'openCrew()','link')}
    ${live.events.length?btn((expanded?'收起':'运行记录')+I('list-checks',15),'toggleTrail()','link'):''}</div><div class="tags">${actions}</div></div>
    ${progress}
    ${live.superpowers?'<div class="tags small">Superpowers · 主会话协作'+(job?.sessions?.length?' · 回执 '+job.sessions.filter(s=>s.state==='returned').length+'/'+job.sessions.length+' · 详见团队协作':' · 按需交接')+'</div>':''}
    ${live.moved?'<p class="alert">巡检仓库有变动，旧候选已失效。请重新提交。</p>':''}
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
  modal('验收此候选版本',`<p class="mt">版本 ${e(live.pending.slice(0,8))} · ${live.ci?'仅以本次检查范围为准。':'本次仅验收文档与设计文案，未运行项目业务检查。'}</p><p>记录本地验收结果，保留原始文件。不会提交、合并或发布。</p>${comparison()}<div class="bt mt">${btn('返回','closeDlg()')}${btn('确认验收',"sendLive('accept')",'btn primary')}</div>`);
}
function confirmRun(){
  selected=live.serial;
  const choices=Object.entries(state.answers).map(([k,a])=>(D.choices[k]?.[0]||'')+' → '+a);
  const items=choices.concat(state.notes.map(n=>n.context+' · '+n.text));
  if(!items.length){go(5);toast('请先选择方案，或保存修改意见');return}
  modal('提交给 Codex',`<p class="mt">以下内容将与项目文字资料一并发送。执行后自动检查、复核，最多返修两轮。</p>
    ${live.superpowers?'<p class="small">设计、计划、调试和文件测试会按需等待当前 Codex 主会话。回执将随任务发给后续角色。</p>':''}
    <label class="teamMode"><input id="teamMode" type="checkbox" checked ${live.scope.length?'disabled':''}>协作交付</label>
    <p class="small">${live.scope.length?'文件候选必须经过调查和验收设计。':'小改动可取消勾选，保留执行、检查和独立复核。'} 主控按需求选择角色，每个角色单独调用 Codex，返修会增加调用。</p>
    <div class="feedback rule">${items.map(v=>'<p>'+e(v)+'</p>').join('')}</div>
    <p class="rule">${live.scope.length?'候选文件会一并发送 · '+live.scope.map(e).join('、'):'范围限于文档、提议流程与设计文案。'} 原始文件保持不变。${live.watch?'同时巡检已配置仓库的提交标题和文件名。':''}</p>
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
    if(live.stale||live.moved)D.checks=D.checks.map(v=>[...v.slice(0,3),'todo','基线已变更，需复验']);
    if(live.jobs.at(-1)?.id!==window.lastJob){
      watchedJob='';window.lastJob=live.jobs.at(-1)?.id;
    }
    draw();
  }catch{disconnected=true;paintLive()}
  finally{polling=false}
}
draw();
syncLive();
setInterval(syncLive,1000);
