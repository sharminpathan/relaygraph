export type JSONValue = null | boolean | number | string | JSONValue[] | {[key:string]:JSONValue};
export type JSONObject = {[key:string]:JSONValue};
export interface Workflow {name:string;version:string;description?:string;input_schema?:JSONObject;nodes:JSONObject[]}
export type Status = "queued"|"running"|"paused"|"completed"|"failed"|"attention"|"cancelled";
export interface RunSummary {id:string;name:string;version:string;status:Status;created:number;updated:number}
export interface Run extends RunSummary {inputs:JSONObject;spec:Workflow;tasks:{node:string;state:string;attempt:number;output:JSONValue;error:string|null;effect:"read"|"write";approval:number|null}[]}
export interface Event {seq:number;at:number;node:string|null;event:string;detail:JSONObject}
export class APIError extends Error {status:number;constructor(status:number)}
export class Client {
 constructor(options:{url?:string;token:string;timeout?:number});
 assistants():Promise<Workflow[]>; createAssistant(config:{name:string;version:string;provider:string;model:string;instructions?:string;tools?:string[];personal_memory?:boolean}):Promise<{digest:string}>;
 chat(name:string,version:string,message:string,options?:{thread?:string;key?:string}):Promise<{id:string;thread:string}>;
 chats():Promise<JSONObject[]>; history(thread:string):Promise<JSONObject[]>;
 capabilities():Promise<JSONObject>; usage():Promise<{submitted_runs:number;request_limit_per_minute:number}>; catalog():Promise<JSONObject>; templates():Promise<JSONObject>;
 workflows():Promise<Workflow[]>; register(workflow:Workflow):Promise<{digest:string}>;
 submit(name:string,version:string,inputs?:JSONObject,key?:string):Promise<string>;
 submitWorkflow(workflow:Workflow,inputs?:JSONObject,key?:string):Promise<string>;
 jobs():Promise<RunSummary[]>; run(id:string):Promise<Run>; events(id:string,after?:number):Promise<Event[]>;
 approve(id:string,node:string,allow?:boolean):Promise<Run>; cancel(id:string):Promise<Run>;
 schedules():Promise<JSONObject[]>; schedule(name:string,version:string,interval:number,inputs?:JSONObject):Promise<string>;
 disableSchedule(id:string):Promise<{disabled:boolean}>;
 goals():Promise<JSONObject[]>; createGoal(plan:JSONObject):Promise<JSONObject>; goal(id:string):Promise<JSONObject>; goalEvents(id:string,after?:number):Promise<JSONObject[]>;
 goalAction(id:string,action:"activate"|"pause"|"resume"|"cancel"):Promise<JSONObject>; proposeWorkflow(objective:string,provider:string,model:string):Promise<{id:string}>; proposeGoal(objective:string,provider:string,model:string):Promise<{id:string}>;
 memories():Promise<JSONObject[]>; remember(key:string,value:string):Promise<JSONObject>; forget(key:string):Promise<JSONObject>;
 skills():Promise<JSONObject[]>; installSkill(bundle:JSONObject):Promise<JSONObject>;
 wait(id:string,options?:{timeout?:number;poll?:number}):Promise<Run>;
}
