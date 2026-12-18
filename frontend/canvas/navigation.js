let beforePanel=null;
function unload(){
  clearTimeout(clickTimer);
  if(beforePanel)view=beforePanel;
  beforePanel=null;

  selected=-1;focusCase="";
  $("panel").hidden=true;
  document.body.classList.remove("inspect");
}
function navigate(i,route,mode){
  flushViewport();
  unload();
  page=i;path=route;system=mode;
  build();chrome();drawCards();
  restoreCamera();remember();
}
function enter(i){
  const c=cards[i];
  if(!canOpen(c)){inspect(i,1);return}
  navigate(page<0?i:page,page<0?[]:[...path,c.n.id],true);
}
function back(){
  if(selected>=0)closePanel();
  else if(path.length)navigate(page,path.slice(0,-1),true);
  else if(page>=0)navigate(-1,[],false);
  else if(system)navigate(-1,[],false);
}
function closePanel(){
  if(beforePanel)view=beforePanel;
  beforePanel=null;
  selected=-1;focusCase="";
  $("panel").hidden=true;
  document.body.classList.remove("inspect");
  drawCards();paint();remember();
}
function inspect(i,t=0,k=""){
  const c=cards[i];
  if(!c)return;
  flushViewport();
  if(selected<0)beforePanel={...view};
  selected=i;tab=t;focusCase=k;
  $("panel").hidden=false;
  document.body.classList.add("inspect");
  drawCards();panel();remember();
  const {x,y,z}=view;
  if(c.x*z+x<10||c.y*z+y<74||(c.x+c.w)*z+x>stage.clientWidth-10||
      (c.y+c.h)*z+y>stage.clientHeight-85||z<.6)
    center(c.x+c.w/2,c.y+c.h/2,clamp(Math.min(Math.max(1,z),(stage.clientHeight-180)/c.h,(stage.clientWidth-30)/c.w),.15,2));
  else paint();
}
