// Read-only project views share the board's dialog, evidence renderer and safe handoff.
const projectInsight=(()=>{
  $("lanes").insertAdjacentHTML("beforebegin",btn("insight","",icon("layers")+"项目速览"+icon("right"),"打开项目速览","planLink insightLink"));
  const modes={brief:"30 秒简报",map:"规则地图",play:"情景推演"};
  const model=insightModel;
  const rows=cases, get=k=>data.cases[k];
  const index=model.catalogue(rows,flow,data.insightGroups);
  const topics=model.topics(rows,data.events||[],flow);
  const locationOf=new Map();
  index.forEach((g,i)=>g.rules.forEach((r,j)=>r.keys.forEach(k=>locationOf.set(k,[i,j]))));
  const subsets=[
    ["需重新验收",c=>c.reaccept],["待推进",c=>c.lane==="todo"],
    ["其余待验证",c=>c.lane==="verify"&&!c.reaccept],
    ["沿用验收",c=>c.lane==="accepted"&&c.status==="retained"],
    ["人工已验收",c=>c.lane==="accepted"&&c.status==="manual"],
    ["当前通过",c=>c.lane==="accepted"&&c.status==="pass"]
  ].map(([label,check])=>({label,keys:rows.filter(([,c])=>check(c)).map(([k])=>k)}));
  const all=rows.map(([k])=>k);
  const sharedKeys=all.filter(k=>model.shared(get(k)));
  const ready=all.filter(k=>get(k).phase==="ready");
  let mode="brief",topic=0,group=0,rule=0,playing=ready[0],trail=[],stale=false;
  let stack=[],current,clock;
  const action=(a,k,text,cls="")=>btn("insight-"+a,k,text,"",cls);
  const count=keys=>'<small>'+keys.length+'</small>';
  const last=c=>c.history.find(r=>r.run===(c.failedRun||c.retainedRun||c.manualRun))||c.history[0];
  const empty='<p class="note">暂无可查看的用例。</p>';

  function route(){
    const match=/^#insight(?:\/(map|play|brief))?$/.exec(location.hash);
    if(match)open(match[1]||"brief");
  }
  function open(next="brief"){
    mode=next;
    if(live&&location.hash.startsWith("#insight"))history.replaceState(null,"","#insight/"+mode);
    stack=[];
    draw({page:mode});
  }
  function push(page,props={}){
    stack.push({...current,scroll:modal.scrollTop});
    draw({page,...props});
  }
  function back(){
    if(stack.length)draw(stack.pop());
    else modal.close();
  }
  function changed(){
    stale=true;
    if($("insightUpdate"))$("insightUpdate").hidden=false;
  }
  function draw(view){
    current=view;
    clearInterval(clock);
    const tabs=Object.entries(modes).map(([id,name])=>action("mode",id,name,id===mode?"active":"")).join("");
    const views={brief:briefView,map:mapView,play:playView,detail:detailView,list:listView,read:readView};
    const content=views[view.page](view);
    dialog("项目速览",`<div id="insightUpdate" class="caution" ${stale?"":"hidden"}>工作台数据已更新，当前仍显示打开时的记录。${action("refresh","","刷新数据")}</div>
      <div class="ixTools">
        ${stack.length?action("back","",icon("back")+"返回","ixBack"):'<nav>'+tabs+'</nav>'}
        <span class="ixProject">${esc(data.title)} · R${esc(data.revision)}</span>
        ${action("search","",icon("search")+"搜索 "+rows.length+" 条","ixOutline")}
      </div><div class="ixBody">${content}</div>`,"insight");
    if(view.page==="list"){
      const search=$("ixQuery");
      search.value=view.query||"";
      search.oninput=()=>{
        view.query=search.value;
        $("ixResults").innerHTML=results(view);
      };
      search.focus({preventScroll:true});
    }
    if(view.page==="detail")wireProof(modal,{case:view.key,state:get(view.key).status,run:last(get(view.key))?.run});
    if(view.page==="read"&&view.step==="reading"){
      clock=setInterval(()=>{
        if(!$("ixClock"))return clearInterval(clock);
        $("ixClock").textContent=seconds(view)+" 秒";
      },500);
    }
    modal.scrollTop=view.scroll||0;
  }
  function row(k){
    const c=get(k);
    return action("case",k,`<span>${esc(c.name)}<small>${esc(flow[c.node].name)} · ${c.tests?.length?c.tests.length+" 项关联测试":"无固定测试"}</small></span>${laneBadge(c)}${icon("right")}`,"ixRow");
  }
  function results(view){
    const words=(view.query||"").trim().toLowerCase().split(/\s+/);
    const keys=view.keys.filter(k=>{
      const c=get(k),[i,j]=locationOf.get(k);
      const text=[k,c.name,c.input,c.expect,c.platform,flow[c.node].name,index[i].question,
        index[i].rules[j].name,...(c.tests||[])].join(" ").toLowerCase();
      return words.every(w=>text.includes(w));
    });
    return '<div class="label">匹配 '+keys.length+' 条</div>'+(keys.map(row).join("")||empty);
  }
  function listView(v){
    return `<h2>${esc(v.title)}</h2><input id="ixQuery" aria-label="搜索项目用例" placeholder="查行为、预期、用例 ID 或测试名"><div id="ixResults">${results(v)}</div>`;
  }
  function takeaway(t){
    if(t.keys.length!==1||t.event)return t.body;
    const c=get(t.keys[0]);
    if(c.phase==="review")return flow[c.node].desc;
    if(c.status==="stale")return "新预期 · "+c.expect;
    return last(c)?.headline||c.expect||t.body;
  }
  function evidencePath(k){
    const c=get(k),r=last(c);
    if(c.phase!=="ready")return "";
    const graph=flat(flow[c.node].logic).filter(n=>c.steps.includes(n.id));
    const steps=graph.slice(0,4).map(n=>{
      const state=r?.observations?.[n.id]?.[0];
      return '<div><b>'+esc(n.name)+'</b>'+badge(state||"unverified")+'</div>';
    });
    const label=graph.length>4?" · 前 4 步":"";
    return '<div class="ixCallout">'+field("当前预期",c.expect)+
      (steps.length?'<div class="label">记录中的步骤'+label+(r?" · "+dateSafe(r.at):"")+'</div><div class="ixSteps">'+
      steps.join(icon("right"))+'</div>':"")+'</div>';
  }
  function briefView(){
    const t=topics[topic];
    if(!t)return empty;
    const nav=topics.map((item,i)=>action("topic",i,`<span><small>${item.label}</small>${esc(item.title)}</span>${icon("right")}`,"ixChoice "+(i===topic?"active":""))).join("");
    const summary=subsets.map(({label,keys},i)=>keys.length?action("subset",i,esc(label)+count(keys),"ixStat"):"").join("");
    const item=t.event;
    const detail=item?`<div class="ixBefore">${field("调整前",item.before)}${icon("right")}${field("记录的变化",item.after)}</div>
      <p class="note">${dateSafe(item.at)} · ${esc(t.source)} · 变更记录不代表已交付。</p>`:
      `<p>${esc(takeaway(t))}</p>${t.keys.length===1?evidencePath(t.keys[0]):""}`;
    return `<div class="spread ixHeadline"><h2>这次有什么值得看？</h2>${action("read","",icon("history")+"试试 30 秒接手","ixOutline")}</div>
      <div class="ixBrief"><aside><div class="ixSheet">${nav}</div>
        <div class="ixStats"><b>全部用例 · ${rows.length}</b><div class="ixBar">${subsets.map(({keys},i)=>keys.length?'<i class="ixColor'+i+'" style="flex:'+keys.length+'"></i>':"").join("")}</div>${summary}
          ${sharedKeys.length?action("shared","","抽查共用测试 · "+sharedKeys.length+icon("right"),"ixText"):""}</div>
      </aside><section class="ixSheet ixFeature">
        <small>${t.label} · ${t.keys.length} 条相关用例</small><h2>${esc(t.title)}</h2>${detail}
        <div class="ixList">${t.keys.slice(0,3).map(row).join("")}</div>
        <div class="spread">${action("locate",t.keys[0],icon("logic")+"定位到规则","ixText")}
          ${t.keys.length>3?action("related","","查看全部 "+t.keys.length+" 条"+icon("right"),"primary"):action("case",t.keys[0],"查看证据"+icon("right"),"primary")}
        </div></section></div>`;
  }
  function mapView(){
    if(!index.length)return empty;
    const selected=index[group],active=selected.rules[rule];
    const total=index.reduce((n,g)=>n+g.rules.length,0);
    return `<div class="ixHeadline"><h2>你想弄清哪个问题？</h2><p>${index.length} 个主题 → ${total} 条规则 → ${rows.length} 条用例</p></div>
      <div class="ixMap ixSheet"><section><h3>01　选择主题</h3>
        ${index.map((g,i)=>action("group",i,`<span>${esc(g.question)}</span>${count(g.rules.flatMap(r=>r.keys))}${icon("right")}`,"ixChoice "+(i===group?"active":""))).join("")}</section>
      <section id="ixRules"><h3>02　要守住的规则</h3>
        ${selected.rules.map((r,j)=>action("rule",j,`<span>${esc(r.name)}<small>${r.keys.length} 条用例</small></span>${icon("right")}`,"ixChoice "+(j===rule?"active":""))).join("")}</section>
      <section id="ixCases"><h3>03　用什么验证 · ${active.keys.length}</h3>${active.keys.map(row).join("")}</section></div>`;
  }
  function detailView({key}){
    const c=get(key),r=last(c),page=flow[c.node],[i,j]=locationOf.get(key);
    const history=c.history.map(h=>`<details><summary>${badge(h.status)}　${dateSafe(h.at)} · R${esc(h.revision)}</summary>
      <div class="content">${report(c,h)}${Object.entries(h.versions).map(([repo,sha])=>field(repo,sha)).join("")}
      ${Object.entries(h.worktrees||{}).map(([repo,sha])=>field(repo+" · 工作区快照",sha)).join("")}</div></details>`).join("");
    const steps=flat(page.logic).filter(s=>c.steps.includes(s.id)).map(s=>{
      const obs=r?.observations?.[s.id];
      return `<div class="box"><div class="spread"><b>${esc(s.name)}</b>${obs?badge(obs[0]):badge("unverified")}</div>
        <p>${esc(s.desc)}</p><p class="note">${esc(obs?.[1]||"没有单独的步骤证据")}</p></div>`;
    }).join("");
    return `<article class="ixProof"><div class="spread">${action("locate",key,esc(index[i].question)+" · 规则 "+(j+1),"ixText")}${laneBadge(c)}</div>
      <h2>${esc(c.name)}</h2><small>${esc(page.name)} · ${esc(key)} ${esc(c.platform)}</small>
      ${field("输入与操作",c.input)}${field("当前预期",c.expect)}
      <div class="ixCallout">${r?`<b>结论依据 · ${dateSafe(r.at)} · R${esc(r.revision)}</b> ${badge(r.status)}
        <p>${esc(r.headline)}</p><p>${esc(Object.values(r.versions).join(" / "))}</p>`:"暂时没有实测记录。"}
        ${c.status==="retained"?"<p>沿用原验收，当前改动尚未由这份记录重新验证。</p>":""}
        ${c.status==="manual"&&c.assessment?.state==="waiting"?"<p>人工已确认，仍缺自动实测。</p>":""}
        ${c.lane==="todo"?"<p>当前范围尚未提交验证。</p>":""}</div>
      <div class="ixActions">${c.phase==="ready"?action("try",key,"用这条推演","primary"):""}
        ${action("canvas",key,"定位原画布","ixOutline")}
        ${page.reviewState?btn("versions",c.node,"版本与方案","","ixOutline"):""}
        <button class="handoff ixOutline">带回 Codex</button></div><div class="copyArea" hidden></div>
      <h3>步骤与测试依据</h3>${model.shared(c)?'<p class="caution">多步共用测试清单，请核对每一步是否都有对应断言。</p>':""}
      ${steps}${field("关联测试",c.tests?.join("\n")||"没有固定绑定的自动测试")}
      <h3>历史记录 · ${c.history.length}</h3>${history||'<p class="note">尚无历史记录。</p>'}
      <details><summary>关联 PR 与代码来源</summary><div class="content">${linksHtml({matches:[[key,c]]})}</div></details></article>`;
  }

  function playView(){
    if(!playing)return '<p>项目暂无已进入验证阶段的用例。待评审与开发中的用例不参与推演。</p>';
    const c=get(playing),out=model.simulate(c,trail);
    const status=out.reaccept?"需要重验":names[out.state];
    const path=trail.map(a=>icon("right")+"<span>"+model.actions[a]+"</span>").join("");
    return `<div class="ixHeadline"><h2>什么时候才需要重验？</h2><p>以当前记录为起点，假设依次执行。只模拟验收结论，不运行测试、不写入数据。</p></div>
      <div class="ixPlay"><section class="ixSheet">
        <div class="spread"><b>${esc(c.name)}</b>${action("choose","","换一条","ixText")}</div>
        <div class="ixScene"><small>真实起点 · ${badge(c.status)}</small>
          <h2 class="${out.reaccept?"ixDanger":""}">${esc(status)}</h2><p>${esc(out.reason)}</p>
          <div class="ixPath">${badge(c.status)}${path}</div></div>
        <div class="spread"><b>接下来发生什么？</b><div>${trail.length?action("undo","","撤销")+action("reset","","重置"):""}</div></div>
        <div class="ixEvents">${Object.entries(model.actions).map(([id,name])=>action("event",id,name,"ixOutline")).join("")}</div>
      </section><aside class="ixSheet"><h3>试一条路径</h3>
        ${[["改动会打扰我吗？",["edit","skip"]],["我确认了，失败还在吗？",["fail","manual"]],["为什么通过后还要重验？",["pass","criteria"]]].map(([label,seq])=>
          action("path",seq.join(","),`<span>${label}<small>${seq.map(a=>model.actions[a]).join(" → ")}</small></span>`,"ixChoice")).join("")}
        <div class="ixCallout">用例原始预期<p>${esc(c.expect)}</p>${action("case",playing,"查看真实证据"+icon("right"),"ixText")}</div>
      </aside></div>`;
  }
  const seconds=v=>Math.floor((Date.now()-v.start)/1000);
  function readView(v){
    const recall=v.step==="recall";
    return `<div class="ixRead"><h2>${recall?"你记住了什么？":"30 秒接手"}</h2>
      <p class="note">${v.step==="reading"?'<b id="ixClock">'+seconds(v)+' 秒</b>':"阅读用时 "+v.time+" 秒"} · 自己判断是否看懂，不记录验收。</p>
      ${topics.map((t,i)=>recall?`<div class="ixCallout">${i+1}　${t.label}涉及什么？接下来该做什么？</div>`:
        `<div class="ixCallout"><small>${t.label}</small><h3>${esc(t.title)}</h3><p>${esc(takeaway(t))}</p>
          ${action("case",t.keys[0],"查看预期与证据"+icon("right"),"ixText")}</div>`).join("")}
      ${v.step==="reading"?action("recall","","读完了，收起内容","primary"):recall?
        action("answer","","对照答案","primary"):action("again","","再读一次","ixOutline")}</div>`;
  }

  function showList(title,keys,choose=false){push("list",{title,keys,choose})}
  function selectPlay(key){playing=key;trail=[];open("play")}
  function jump(id){
    if(innerWidth<801)$(id)?.scrollIntoView({block:"start"});
  }
  function click(op,key){
    const i=Number(key);
    switch(op){
      case "back":back();break;
      case "refresh":location.reload();break;
      case "mode":open(key);break;
      case "topic":topic=i;draw({page:"brief"});break;
      case "related":showList(topics[topic].title,topics[topic].keys);break;
      case "shared":showList("多步骤共用测试清单",sharedKeys);break;
      case "subset":showList(subsets[i].label,subsets[i].keys);break;
      case "search":showList("搜索全部用例",all);break;
      case "case":if(current.choose)selectPlay(key);else push("detail",{key});break;
      case "canvas":modal.close();goCase(key);break;
      case "locate":[group,rule]=locationOf.get(key);open("map");jump("ixCases");break;
      case "group":group=i;rule=0;open("map");jump("ixRules");break;
      case "rule":rule=i;open("map");jump("ixCases");break;
      case "choose":showList("选择推演起点",ready,true);break;
      case "try":selectPlay(key);break;
      case "event":trail.push(key);open("play");break;
      case "path":trail=key.split(",");open("play");break;
      case "undo":trail.pop();open("play");break;
      case "reset":trail=[];open("play");break;
      case "read":push("read",{step:"reading",start:Date.now()});break;
      case "recall":draw({page:"read",step:"recall",time:seconds(current)});break;
      case "answer":draw({...current,step:"answer"});break;
      case "again":draw({page:"read",step:"reading",start:Date.now()});break;
    }
  }
  modal.addEventListener("click",event=>{
    const button=event.target.closest("[data-op]");
    if(!button?.dataset.op.startsWith("insight-"))return;
    event.stopPropagation();
    click(button.dataset.op.slice(8),button.dataset.key);
  });
  modal.addEventListener("close",()=>{
    clearInterval(clock);
    if(live&&location.hash.startsWith("#insight"))history.replaceState(null,"",location.pathname+location.search);
  });
  modal.addEventListener("cancel",event=>{
    if(modal.classList.contains("insight")&&stack.length){event.preventDefault();back()}
  });
  window.addEventListener("hashchange",route);
  return {open,route,changed};
})();
