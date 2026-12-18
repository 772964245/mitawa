// Work from the active canvas, after archived pages and their cases have been removed.
const insightModel=(()=>{
  function catalogue(rows,pages,definitions){
    const available=new Map(rows), result=[];
    // The first valid assignment wins. Old IDs must not hide newer, unassigned cases.
    for(const group of Array.isArray(definitions)?definitions:[]){
      if(!group?.question||!Array.isArray(group.rules))continue;
      const rules=[];
      for(const rule of group.rules){
        if(!rule?.name||!Array.isArray(rule.cases))continue;
        const keys=rule.cases.filter(key=>available.delete(key));
        if(keys.length)rules.push({name:rule.name,keys});
      }
      if(rules.length)result.push({question:group.question,rules});
    }
    const fallback=new Map();
    for(const [key,c] of available){
      const page=pages[c.node], group=folder(page);
      if(!fallback.has(group))fallback.set(group,new Map());
      const rules=fallback.get(group);
      if(!rules.has(page))rules.set(page,{name:page.name,keys:[]});
      rules.get(page).keys.push(key);
    }
    for(const [question,rules] of fallback)result.push({question,rules:[...rules.values()]});
    return result;
  }

  function shared(c){
    const observations=c.history[0]?.observations;
    return !!c.tests?.length&&c.steps.length>1&&c.steps.every(step=>
      observations?.[step]?.[1]===c.tests.join("、"));
  }

  function topics(rows,events,pages){
    const result=[];
    function add(label,title,body,items,kind){
      if(items.length)result.push({label,title,body,keys:items.map(([k])=>k),kind});
    }
    const failed=rows.filter(([,c])=>c.reaccept);
    const blocked=rows.filter(([,c])=>c.lane==="verify"&&c.status==="blocked");
    const reviews=rows.filter(([,c])=>c.phase==="review");
    const manual=rows.filter(([,c])=>c.lane==="accepted"&&c.status==="manual"&&c.assessment?.state==="waiting");
    const first=rows.filter(([,c])=>c.lane==="verify"&&!c.reaccept&&c.status!=="blocked");
    const sharedSteps=rows.filter(([,c])=>c.lane==="accepted"&&shared(c));
    add("需要重验",failed.length+" 条用例失败或标准已变","先核对失败与当前标准。单纯的文件变动不会进这个清单。",failed,"danger");
    add("需要选版",new Set(reviews.map(([,c])=>c.node)).size+" 个需求等待确认","打开原方案核对范围。确认开发版不会把用例标成通过。",reviews,"review");
    add("验证受阻",blocked.length===1?blocked[0][1].name:blocked.length+" 条验证受阻",
        "先看受阻原因，再判断需要谁来补充证据。",blocked,"blocked");
    const recent=[...events].filter(e=>pages[e.node]&&rows.some(([,c])=>c.node===e.node))
      .sort((a,b)=>Date.parse(b.at)-Date.parse(a.at))[0];
    if(recent){
      const page=pages[recent.node], selected=page.reviewState?.selected;
      add("最近变更",recent.title,recent.after,rows.filter(([,c])=>c.node===recent.node),"change");
      result.at(-1).event=recent;
      result.at(-1).source=page.name+(selected?" · 已选定 V"+selected:"");
    }
    add("仍缺实测",manual.length===1?manual[0][1].name:manual.length+" 条已人工确认，仍缺自动实测",
        "保留人工决定，单独跟进客观证据。",manual,"manual");
    add("待验证",first.length+" 条等待验证","初验、补充验证和主动复测分开保留，不计作失败。",first,"waiting");
    add("证据抽查",sharedSteps.length+" 条用例中，多步共用测试清单","共用清单只是一条线索。展开用例，看看每个动作是否都有对应的观察记录。",sharedSteps,"shared");
    if(!result.length)add("当前状态","当前没有已登记的重验或待评审项","这里只展示已有记录，未运行的测试不会计作通过。",rows,"status");
    return result.slice(0,3);
  }

  const actions={edit:"改共享文件",skip:"测试跳过",fail:"测试失败",manual:"人工确认",pass:"复测通过",criteria:"修改验收标准"};
  function simulate(c,events){
    let state=c.status, reason="从当前工作台的真实结论开始。选择一个事件查看下一步。";
    for(const action of events){
      const unresolved=state==="fail"||state==="stale";
      if(action==="fail"){
        state="fail";reason="这条测试失败，需要重验。其他用例保持原有结论。";
      }else if(action==="criteria"){
        state="stale";reason="验收标准已变，旧记录只能用于追溯。需要按新标准重验。";
      }else if(action==="pass"){
        state="pass";reason="假设当前标准下的所有必要步骤都已实测通过，无需继续重验。";
      }else if(unresolved){
        reason=actions[action]+"不能解除重验要求。仍需按当前标准完成复测。";
      }else if(action==="manual"){
        state="manual";reason="保留人工决定，自动化实测证据没有增加。";
      }else{
        if(state==="pass")state="retained";
        reason=action==="edit"?"改文件只触发选测，保留已有结论。":"跳过不会产生通过证据，也不会清除已有结论。";
      }
    }
    return {state,reason,reaccept:state==="fail"||state==="stale"};
  }
  return {catalogue,topics,shared,actions,simulate};
})();
