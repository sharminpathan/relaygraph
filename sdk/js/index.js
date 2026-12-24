export class APIError extends Error {
  constructor(status) { super(`RelayGraph request failed (HTTP ${status})`); this.status = status; }
}
export class Client {
  constructor({url = "http://127.0.0.1:8765", token, timeout = 30000} = {}) {
    const u = new URL(url);
    if (u.username || u.password || u.search || u.hash || u.pathname !== "/" ||
        (u.protocol !== "https:" && !(u.protocol === "http:" && ["127.0.0.1","localhost","[::1]"].includes(u.hostname)))) {
      throw new Error("Use an HTTPS origin outside loopback");
    }
    if (!token) throw new Error("API token required");
    this.url = u.origin; this.token = token; this.timeout = timeout;
  }
  async request(path, body, key) {
    const headers = {Authorization: "Bearer " + this.token, Accept:"application/json"};
    if (body !== undefined) headers["Content-Type"]="application/json";
    if (key !== undefined) headers["Idempotency-Key"]=key;
    const r = await fetch(this.url+path, {method:body===undefined?"GET":"POST",
      headers,body:body===undefined?undefined:JSON.stringify(body),redirect:"error",signal:AbortSignal.timeout(this.timeout)});
    if (!r.ok) throw new APIError(r.status);
    return r.json();
  }
  assistants(){return this.request("/api/assistants")}
  createAssistant(config){return this.request("/api/assistants",config)}
  chat(name,version,message,{thread,key}={}){return this.request("/api/chats",{name,version,message,thread,key})}
  chats(){return this.request("/api/chats")}
  history(thread){return this.request("/api/chats/"+encodeURIComponent(thread))}
  capabilities(){return this.request("/api/capabilities")}
  usage(){return this.request("/api/usage")}
  catalog(){return this.request("/api/catalog")}
  templates(){return this.request("/api/templates")}
  workflows(){return this.request("/api/workflows")}
  register(workflow){return this.request("/api/workflows",{workflow})}
  async submit(name,version,inputs={},key){return (await this.request("/api/jobs",{name,version,inputs},key)).id}
  async submitWorkflow(workflow,inputs={},key){return (await this.request("/api/jobs",{workflow,inputs},key)).id}
  jobs(){return this.request("/api/jobs")}
  run(id){return this.request("/api/jobs/"+encodeURIComponent(id))}
  events(id,after=0){return this.request("/api/jobs/"+encodeURIComponent(id)+"/events?after="+encodeURIComponent(after))}
  approve(id,node,allow=true){return this.request("/api/jobs/"+encodeURIComponent(id)+"/approve",{node,allow})}
  cancel(id){return this.request("/api/jobs/"+encodeURIComponent(id)+"/cancel",{})}
  schedules(){return this.request("/api/schedules")}
  async schedule(name,version,interval,inputs={}){return (await this.request("/api/schedules",{name,version,interval,inputs})).id}
  disableSchedule(id){return this.request("/api/schedules/"+encodeURIComponent(id)+"/disable",{})}
  goals(){return this.request("/api/goals")}
  createGoal(plan){return this.request("/api/goals",plan)}
  goal(id){return this.request("/api/goals/"+encodeURIComponent(id))}
  goalEvents(id,after=0){return this.request("/api/goals/"+encodeURIComponent(id)+"/events?after="+encodeURIComponent(after))}
  goalAction(id,action){if(!["activate","pause","resume","cancel"].includes(action))throw Error("Invalid goal action");return this.request("/api/goals/"+encodeURIComponent(id)+"/"+action,{})}
  proposeWorkflow(objective,provider,model){return this.request("/api/workflows/propose",{objective,provider,model})}
  proposeGoal(objective,provider,model){return this.request("/api/goals/propose",{objective,provider,model})}
  memories(){return this.request("/api/personal-memory")}
  remember(key,value){return this.request("/api/personal-memory",{key,value})}
  forget(key){return this.request("/api/personal-memory",{key,action:"forget"})}
  skills(){return this.request("/api/skills")}
  installSkill(bundle){return this.request("/api/skills",bundle)}
  async wait(id,{timeout=60000,poll=200}={}){
    if (timeout<=0 || poll<=0) throw new Error("Positive timeout and poll required");
    const deadline=Date.now()+timeout;
    for(;;){
      const run=await this.run(id);
      if(["completed","paused","failed","attention","cancelled"].includes(run.status)) return run;
      const remaining=deadline-Date.now();
      if(remaining<=0) throw new Error("Run still active; resume with its ID");
      await new Promise(resolve=>setTimeout(resolve,Math.min(poll,remaining)));
    }
  }
}
