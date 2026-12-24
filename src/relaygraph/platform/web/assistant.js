"use strict";
let bots=[], thread=null, activeRun=null, revision=0, taskItems=[];
const botKey=w=>JSON.stringify([w.name,w.version]);
const currentBot=()=>bots.find(w=>botKey(w)===$("bot").value);
function startChat(){
 revision++;thread=null;activeRun=null;$("message").value="";$("send").disabled=false;
 const bot=currentBot(), area=$("transcript");area.replaceChildren();
 $("composer").classList.toggle("hidden",!bot);
 if(!bot){area.append(el("p","No assistants are available for this token. Open Tasks to see permitted workflows."));return;}
 const model=bot.nodes[0].config.models?.[0];
 $("modelhint").textContent=model?model.provider+" · "+model.model+" · Saved locally, sent to provider":"Local rules · No model or API key";
 const intro=el("div",undefined,"intro");
 intro.append(el("h2",model?bot.name:"Turn meeting notes into a checklist"),el("p",bot.description));
 if(!model){
  const demo=el("button","Try example notes");
  demo.onclick=()=>{$("message").value="Decision: Launch on Monday\nTODO: Priya to review pricing\nTODO: Send the release notes\nWho is covering support?";$("message").focus();};
  intro.append(demo);
 }
 area.append(intro);
}
async function recent(){
 const rows=await request("/api/chats");
 const list=$("threads");list.replaceChildren();
 for(const row of rows){
  const b=el("button",row.message.slice(0,52),"thread");b.append(el("small",row.name));
  b.onclick=guarded(async()=>{$("bot").value=botKey(row);startChat();thread=row.thread;await refreshChat();});list.append(b);
 }
}
async function loadHome(){
 const existing=$("bot").value;
 bots=await request("/api/assistants");
 fillSelect($("bot"),bots.map(w=>[botKey(w),w.name+" · v"+w.version]));
 if(bots.some(w=>botKey(w)===existing))$("bot").value=existing;
 if(thread)await refreshChat();else startChat();
 await recent();
}
async function refreshChat(){
 const rev=revision;
 const rows=await request("/api/chats/"+thread);
 if(rev!==revision)return;
 const area=$("transcript");area.replaceChildren();
 for(const r of rows){
  area.append(el("div",r.message,"bubble user"));
  const msg=el("div",r.output||r.error||r.status,"bubble");
  const inspect=el("button","View run","inspect");
  inspect.onclick=()=>{currentJob=r.job;show("runs");};msg.append(inspect);area.append(msg);
 }
 const last=rows.at(-1);
 activeRun=["queued","running"].includes(last.status)?last.job:null;
 $("send").disabled=!!activeRun;
 area.scrollTop=area.scrollHeight;
}
$("bot").onchange=startChat;$("newchat").onclick=startChat;
$("composer").onsubmit=guarded(async()=>{
 const w=currentBot(),message=$("message").value.trim(), rev=revision;
 if(!message||!w||$("send").disabled)return;
 $("send").disabled=true;
 try{
  const r=await request("/api/chats",{name:w.name,version:w.version,thread,message,key:crypto.randomUUID()});
  if(rev===revision){thread=r.thread;activeRun=r.id;$("message").value="";await refreshChat();}
  await recent();
 }finally{if(!activeRun)$("send").disabled=false;}
});
let polling=false;
setInterval(async()=>{if(!token||view!=="home"||!activeRun||polling)return;polling=true;try{await refreshChat();}catch(e){notify(e.message);}finally{polling=false;}},900);
$("createbot").onclick=guarded(async()=>{
 const data=await request("/api/catalog");
 fillSelect($("provider"),data.providers.map(p=>[p.id,p.name+(p.configured?"":" · credential required")]));
 fillSelect($("readtools"),data.operations.filter(o=>o.enabled&&o.effect==="read").map(o=>[o.id,o.id]));
 $("botform").classList.remove("hidden");$("botname").focus();
});
$("closebot").onclick=()=>$("botform").classList.add("hidden");
$("botform").onsubmit=guarded(async()=>{
 const agent={name:$("botname").value,version:$("botversion").value,provider:$("provider").value,model:$("model").value,instructions:$("instructions").value,tools:[...$("readtools").selectedOptions].map(o=>o.value),personal_memory:$("use-memory").checked};
 await request("/api/assistants",agent);$("closebot").click();thread=null;await loadHome();$("bot").value=botKey(agent);startChat();
});
async function loadLibrary(){
 const saved=await request("/api/workflows");
 const items=new Map(Object.values(templates).map(t=>[botKey(t.workflow),t]));
 for(const w of saved)if(!items.has(botKey(w)))items.set(botKey(w),{workflow:w,inputs:{}});
 taskItems=[...items.values()];drawTasks();
}
function drawTasks(){
 const cards=$("taskcards");cards.replaceChildren();
 for(const item of taskItems){
  const w=item.workflow;
  if(!(w.name+" "+(w.description||"")).toLowerCase().includes($("tasksearch").value.toLowerCase()))continue;
  const card=el("article",undefined,"card integration"),run=el("button","Open task");
  run.onclick=()=>taskForm(item);
  const edit=el("button","Edit in Studio");edit.onclick=()=>{spec=structuredClone(w);selected=spec.nodes[0].id;$("inputs").value=json(item.inputs);show("workspace");render();};
  card.append(el("h2",w.name+" · v"+w.version),el("p",w.description||w.nodes.length+" steps"),run);if(!scoped)card.append(edit);cards.append(card);
 }
 if(!cards.children.length)cards.append(el("p","No matching tasks."));
}
$("tasksearch").oninput=drawTasks;
function taskForm({workflow:w,inputs}){
 const form=$("taskform");form.classList.remove("hidden");form.replaceChildren(el("h2",w.name));
 const schema=w.input_schema,fields=[];
 for(const [key,field] of Object.entries(schema?.properties||{inputs:{type:"object"}})){
  const label=el("label",key.replaceAll("_"," ")),complex=["object","array"].includes(field.type);
  const input=el(complex?"textarea":field.type==="boolean"?"select":"input");
  if(field.type==="boolean")fillSelect(input,[["","Select"],["true","Yes"],["false","No"]]);
  if(["integer","number"].includes(field.type)){input.type="number";input.step=field.type==="integer"?"1":"any";}
  input.required=!schema||schema.required?.includes(key);
  const initial=schema?inputs[key]:inputs;
  if(initial!==undefined)input.value=complex?json(initial):String(initial);
  label.append(input);form.append(label);fields.push([key,field.type,input]);
 }
 const interval=el("input");interval.type="number";interval.min="5";interval.placeholder="Leave blank to run once";
 const schedule=el("label","Repeat every (seconds)");schedule.append(interval);
 const action=el("button","Run task","primary");interval.oninput=()=>action.textContent=interval.value?"Create schedule":"Run task";
 if(!scoped)form.append(schedule);form.append(action);form.scrollIntoView({block:"nearest"});
 form.onsubmit=guarded(async()=>{
  const data=Object.create(null);
  for(const [key,type,input] of fields)if(input.value!=="")data[key]=type==="string"?input.value:JSON.parse(input.value);
  const payload=schema?data:data.inputs;
  action.disabled=true;
  try{
   if(interval.value){await request("/api/workflows",{workflow:w});await request("/api/schedules",{name:w.name,version:w.version,inputs:payload,interval:Number(interval.value)});show("schedules");}
   else{currentJob=(await request("/api/jobs",{name:w.name,version:w.version,...(scoped?{}:{workflow:w}),inputs:payload})).id;show("runs");}
  }finally{action.disabled=false;}
 });
}

$("import-task").onclick=()=>$("taskfile").click();
$("taskfile").onchange=guarded(async()=>{
 const file=$("taskfile").files[0];if(!file)return;
 $("taskfile").value="";
 if(file.size>1900000)throw Error("Workflow exceeds the import limit");
 const draft=JSON.parse(await file.text());
 if(!Array.isArray(draft.nodes)||!draft.nodes.length||draft.nodes.length>200)throw Error("Invalid workflow");
 $("definition").value=json(draft);$("inputs").value="{}";
 $("definition").focus();notify("Review the definition, then choose Apply JSON. Nothing has run.");
});
$("export-task").onclick=()=>{
 const url=URL.createObjectURL(new Blob([json(spec)],{type:"application/json"}));
 const link=el("a");link.href=url;link.download=spec.name+"-"+spec.version+".json";link.click();
 setTimeout(()=>URL.revokeObjectURL(url),1000);
};
