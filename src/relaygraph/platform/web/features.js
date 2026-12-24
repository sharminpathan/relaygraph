"use strict";
function downloadArtifact(record){
 const bytes=Uint8Array.from(atob(record.base64),c=>c.charCodeAt(0));
 const url=URL.createObjectURL(new Blob([bytes],{type:"application/octet-stream"})),a=el("a");
 a.href=url;a.download=record.name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
let goalWorkflows=[],goalFields=[],skillBundle=null,installedSkills=[];
function goalInputForm(){
 const w=goalWorkflows.find(w=>botKey(w)===$("goal-workflow").value);
 const panel=$("goal-inputs");panel.replaceChildren();goalFields=[];
 for(const [key,field] of Object.entries(w?.input_schema?.properties||{inputs:{type:"object"}})){
  const label=el("label",key),complex=["object","array"].includes(field.type),input=el(complex?"textarea":field.type==="boolean"?"select":"input");
  if(field.type==="boolean")fillSelect(input,[["","Select"],["true","Yes"],["false","No"]]);
  if(["integer","number"].includes(field.type)){input.type="number";input.step=field.type==="integer"?"1":"any";}
  if(!w?.input_schema)input.value="{}";
  label.append(input);panel.append(label);goalFields.push([key,field.type,input]);
 }
 $("goal-step").disabled=!w;
}
$("goal-workflow").onchange=goalInputForm;
$("goal-step").onclick=guarded(async()=>{
 const w=goalWorkflows.find(w=>botKey(w)===$("goal-workflow").value);
 if(!w)throw Error("Register a workflow first");
 const inputs=Object.create(null);
 for(const [key,type,input] of goalFields)if(input.value!=="")inputs[key]=type==="string"?input.value:JSON.parse(input.value);
 const steps=JSON.parse($("goal-plan").value);if(!Array.isArray(steps))throw Error("Steps must be an array");
 steps.push({name:w.name,version:w.version,inputs:w.input_schema?inputs:inputs.inputs});
 $("goal-plan").value=json(steps);
});
async function loadGoals(){
 const current=$("goal-workflow").value;
 goalWorkflows=await request("/api/workflows");
 fillSelect($("goal-workflow"),goalWorkflows.map(w=>[botKey(w),w.name+" · v"+w.version]));
 if(goalWorkflows.some(w=>botKey(w)===current))$("goal-workflow").value=current;
 goalInputForm();
 const catalog=await request("/api/catalog"),provider=$("goal-provider").value;
 fillSelect($("goal-provider"),catalog.providers.map(p=>[p.id,p.name+(p.configured?"":" · needs credentials")]));
 if(catalog.providers.some(p=>p.id===provider))$("goal-provider").value=provider;
 await refreshGoals();
}
async function refreshGoals(){
 const rows=await request("/api/goals"),list=$("goal-list");list.replaceChildren();
 for(const g of rows){
  const item=el("article",undefined,"goal-item");
  const head=el("div",undefined,"panel-head");head.append(el("h3",g.title),pill(g.status));item.append(head,el("p",g.objective),el("small",`Cycle ${g.cycle+1} · ${g.step}/${g.plan.length} steps completed · ${new Date(g.due*1000).toLocaleString()}`));
  const details=el("details");details.append(el("summary","Review exact plan"),el("pre",json(g.plan)));item.append(details);
  const actions=el("div",undefined,"actions");
  for(const action of ({draft:["activate","cancel"],active:["pause","cancel"],paused:["resume","cancel"],blocked:["cancel"]}[g.status]||[])){
   const b=el("button",action[0].toUpperCase()+action.slice(1),action==="activate"?"primary":"");
   b.onclick=guarded(async()=>{await request("/api/goals/"+g.id+"/"+action,{});await refreshGoals();});actions.append(b);
  }
  if(g.job){const b=el("button","Inspect current run");b.onclick=()=>{currentJob=g.job;show("runs");};actions.append(b);}
  item.append(actions);
  const activity=el("details"),entries=el("div");activity.append(el("summary","Activity / notifications"),entries);
  activity.ontoggle=guarded(async()=>{if(!activity.open)return;const events=await request("/api/goals/"+g.id+"/events");entries.replaceChildren();for(const e of events){const line=el("div",undefined,"event");line.append(el("span",new Date(e.at*1000).toLocaleString()+" · "+e.event));if(e.detail.job){const b=el("button","View run");b.onclick=()=>{currentJob=e.detail.job;show("runs");};line.append(b);}entries.append(line);}});
  item.append(activity);list.append(item);
 }
 if(!rows.length)list.append(el("p","No goals yet. Create a draft above."));
}
$("refresh-goals").onclick=guarded(refreshGoals);
$("goal-form").onsubmit=guarded(async()=>{
 const data={title:$("goal-title").value,objective:$("goal-objective").value,steps:JSON.parse($("goal-plan").value)};
 if($("goal-due").value)data.due=new Date($("goal-due").value).getTime()/1000;
 if($("goal-interval").value)data.interval=Number($("goal-interval").value);
 await request("/api/goals",data);$("goal-plan").value="[]";$("goal-title").value="";$("goal-objective").value="";
 await refreshGoals();notify("Draft saved. Review and activate when ready.");
});
$("goal-propose").onclick=guarded(async()=>{
 const btn=$("goal-propose"),status=$("goal-proposal-status");btn.disabled=true;
 try{
  const proposal=await request("/api/goals/propose",{objective:$("goal-objective").value,provider:$("goal-provider").value,model:$("goal-model").value});
  status.textContent="Planning run "+proposal.id;
  for(let i=0;i<60;i++){
   const run=await request("/api/jobs/"+proposal.id);
   if(run.status==="completed"){
    const draft=run.tasks.find(t=>t.node==="draft")?.output?.structured;
    if(!draft?.steps?.length)throw Error("No usable plan. Add registered workflows manually.");
    $("goal-title").value=draft.title;$("goal-plan").value=json(draft.steps);status.textContent="Review the proposal below. It has not executed.";return;
   }
   if(["failed","attention","cancelled","paused"].includes(run.status))throw Error("Planning run "+run.status+". Inspect Run history.");
   await new Promise(r=>setTimeout(r,1000));
  }
  status.textContent="Planning is still running. Inspect Run history.";
 }finally{btn.disabled=false;}
});
async function loadMemories(){
 const rows=await request("/api/personal-memory"),list=$("memory-list");list.replaceChildren();
 for(const r of rows){const item=el("article",undefined,"goal-item"),b=el("button","Forget");
  item.append(el("h3",r.key),el("p",r.value),b);b.onclick=guarded(async()=>{await request("/api/personal-memory",{key:r.key,action:"forget"});await loadMemories();});list.append(item);}
 if(!rows.length)list.append(el("p","No memories saved."));
}
$("memory-form").onsubmit=guarded(async()=>{
 await request("/api/personal-memory",{key:$("memory-key").value,value:$("memory-value").value});
 $("memory-form").reset();await loadMemories();
});
async function loadSkills(){installedSkills=await request("/api/skills");drawSkills();}
function drawSkills(){
 const list=$("skill-list"),q=$("skill-search").value.toLowerCase();list.replaceChildren();
 for(const r of installedSkills){const m=r.manifest;if(!(m.name+" "+m.publisher+" "+m.description).toLowerCase().includes(q))continue;
  const item=el("article",undefined,"goal-item");item.append(el("h3",m.name+" · "+m.version),el("small","Publisher: "+m.publisher),el("p",m.description),el("p",m.workflows.length+" registered workflows"));list.append(item);}
 if(!list.children.length)list.append(el("p","No installed skills match."));
}
$("skill-search").oninput=drawSkills;
$("skill-file").onchange=guarded(async()=>{
 skillBundle=null;$("skill-install").disabled=true;const file=$("skill-file").files[0];
 if(!file)return;if(file.size>1_100_000)throw Error("Bundle too large");
 const bundle=JSON.parse(await file.text());if(!bundle.manifest||typeof bundle.signature!=="string")throw Error("Invalid signed bundle");
 skillBundle=bundle;$("skill-preview").textContent=json(bundle.manifest);$("skill-install").disabled=false;
});
$("skill-install").onclick=guarded(async()=>{
 if(!skillBundle)return;await request("/api/skills",skillBundle);skillBundle=null;$("skill-file").value="";$("skill-preview").textContent="";$("skill-install").disabled=true;await loadSkills();notify("Bundle installed. Workflows are available in Tasks.");
});
$("design-open").onclick=guarded(async()=>{
 const card=$("design-card");
 if(!card.classList.contains("hidden")){card.classList.add("hidden");return;}
 const c=await request("/api/catalog");fillSelect($("design-provider"),c.providers.map(p=>[p.id,p.name]));card.classList.remove("hidden");
});
$("design-form").onsubmit=guarded(async()=>{
 const b=$("design-submit"),status=$("design-status");b.disabled=true;
 try{
  const draft=await request("/api/workflows/propose",{objective:$("design-objective").value,provider:$("design-provider").value,model:$("design-model").value});
  status.textContent="Design run "+draft.id;
  for(let i=0;i<60;i++){
   const run=await request("/api/jobs/"+draft.id);
   if(run.status==="completed"){
    const proposal=run.tasks[0].output.structured;
    if(!proposal?.nodes?.length)throw Error("No workflow was proposed");
    $("definition").value=json(proposal);$("inputs").value="{}";
    status.textContent="Review the proposed definition below, apply JSON, then save a version. No workflow has run.";
    $("definition").focus();return;
   }
   if(["failed","attention","cancelled","paused"].includes(run.status))throw Error("Design run "+run.status);
   await new Promise(r=>setTimeout(r,1000));
  }
  status.textContent="Design still running. Inspect Run history.";
 }finally{b.disabled=false;}
});
