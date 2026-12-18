function workspaceAction(a,k,i){
  switch(a){
    case "insight":projectInsight.open();break;
    case "project":modal.project(i);break;
    case "recap":openRecap();break;
    case "selection":showPlan(k==="saved");break;
    case "planFilter":modal.filterPlan(k);break;
    case "lane":laneView(k);break;
    case "fold":if(expanded.has(k))expanded.delete(k);else expanded.add(k);drawTree();remember();break;
    case "locate":locate(targets[i]);break;
    case "home":if(!wide.matches)drawer(false);navigate(-1,[],false);fit();break;
    case "platform":{
      const idx=selected, detail=tab, key=focusCase;
      flushViewport();platform=k;navigate(-1,[],false);
      if(idx>=0)inspect(idx,detail,key);
      break;
    }
    case "versions":versions(flow[i],Object.fromEntries(byPage(i)));break;
    case "archived":versions(archived[i].n,archived[i].entries);break;
    case "edition":edition(i);break;
    case "confirmVersion":decide(viewing.n,"approve",i);break;
    case "fork":case "trash":decide(viewing.n,a);break;
    case "restore":decide(archived[i].n,a);break;
  }
}
