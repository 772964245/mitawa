const archived=[],indices=new Map();
data.flow=data.flow.filter((n,i)=>{
  if(!n.reviewState?.trashed){indices.set(i,indices.size);return true}
  archived.push({n,entries:Object.fromEntries(Object.entries(data.cases).filter(([,c])=>c.node===i))});
  return false;
});
for(const [k,c] of Object.entries(data.cases)){
  if(indices.has(c.node))c.node=indices.get(c.node);
  else delete data.cases[k];
}
data.events=(data.events||[]).filter(e=>indices.has(e.node)).map(e=>({...e,node:indices.get(e.node)}));
const flow = data.flow, cases = Object.entries(data.cases), stage = $("stage"), modal = $("modal");
const byPage = i => cases.filter(([,c])=>c.node===i);
const problems = cases.filter(([,c])=>c.lane==="verify"&&["fail","blocked"].includes(c.status));
const pending = cases.filter(([,c])=>c.lane==="verify"&&!["pass","fail","blocked"].includes(c.status));
const changed = Object.values(data.scans).reduce((n,r)=>n+r.files.length,0);
const divider = '<span class="divider"></span>';
const flat = nodes => (nodes||[]).flatMap(n=>[n,...flat(n.children)]);
const titles = ["用例","逻辑","历史","关联 PR"];
