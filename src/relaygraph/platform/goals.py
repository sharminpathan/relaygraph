"""Durable reviewed plans over registered workflow versions.

A plan is data, not executable code. Only administrators may create/activate
goals; every connector write still traverses its independent approval gate.
Admission and progress are transactional across workers.
"""
from __future__ import annotations
import time
import uuid
import math
from .db import Conflict, decode, TERMINAL
from .spec import Workflow
from ..store import encode

SCHEMA = """
CREATE TABLE IF NOT EXISTS goals(
 id TEXT PRIMARY KEY, title TEXT NOT NULL, objective TEXT NOT NULL,
 status TEXT NOT NULL, plan TEXT NOT NULL, step INTEGER NOT NULL DEFAULT 0,
 cycle INTEGER NOT NULL DEFAULT 0, job TEXT REFERENCES jobs(id),
 due REAL NOT NULL, interval REAL, created REAL NOT NULL, updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS goal_events(
 seq INTEGER PRIMARY KEY AUTOINCREMENT, goal TEXT NOT NULL REFERENCES goals(id),
 at REAL NOT NULL, event TEXT NOT NULL, detail TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS goal_due ON goals(status,due);
CREATE INDEX IF NOT EXISTS goal_event_index ON goal_events(goal,seq);
"""
def event(c, goal, kind, detail=None, now=None):
    c.execute("INSERT INTO goal_events(goal,at,event,detail) VALUES(?,?,?,?)",
              (goal,time.time() if now is None else now,kind,encode(detail or {})))

def _view(row):
    d=dict(row); d["plan"]=decode(d["plan"]); return d

def _workflow(c,name,version):
    r=c.execute("SELECT spec FROM workflows WHERE name=? AND version=?",(name,version)).fetchone()
    if not r: raise KeyError("Workflow version not found")
    return Workflow.parse(decode(r["spec"]))

def _text(x, limit):
    if not isinstance(x,str) or not x.strip() or len(x)>limit: raise ValueError("Invalid goal text")
    return x.strip()

def create(execution, data):
    if set(data)-{"title","objective","steps","due","interval"}: raise ValueError("Unknown plan fields")
    title=_text(data["title"],160); objective=_text(data["objective"],8000)
    plan=data["steps"]
    if not isinstance(plan,list) or not 1<=len(plan)<=30: raise ValueError("One to thirty steps required")
    now=time.time(); due=data.get("due",now); interval=data.get("interval")
    if type(due) not in (int,float) or not math.isfinite(due) or not 0<=due<=now+366*86400:
        raise ValueError("Invalid due date")
    if interval is not None and (type(interval) not in (int,float) or not math.isfinite(interval) or not 60<=interval<=365*86400):
        raise ValueError("Invalid repeat interval")
    ident=uuid.uuid4().hex; db=execution.db
    with db.tx() as c:
        steps=[]
        for step in plan:
            if not isinstance(step,dict) or set(step)!={"name","version","inputs"}: raise ValueError("Invalid step")
            w=_workflow(c,step["name"],step["version"]); w.validate_inputs(step["inputs"])
            execution.effects(w)
            steps.append({**step,"digest":w.digest})
        if len(encode(steps).encode())>500_000: raise ValueError("Plan too large")
        c.execute("""INSERT INTO goals(id,title,objective,status,plan,due,interval,created,updated)
                   VALUES(?,?,?,'draft',?,?,?,?,?)""",(ident,title,objective,encode(steps),due,interval,now,now))
        event(c,ident,"draft_created")
    return get(db,ident)

def get(db,ident):
    with db.connect() as c:
        r=c.execute("SELECT * FROM goals WHERE id=?",(ident,)).fetchone()
        if not r: raise KeyError("Goal not found")
        return _view(r)

def list_goals(db):
    with db.connect() as c:
        return [_view(r) for r in c.execute("SELECT * FROM goals ORDER BY updated DESC LIMIT 200")]

def events(db,ident,after=0):
    get(db,ident)
    with db.connect() as c:
        return [{**dict(r),"detail":decode(r["detail"])} for r in c.execute(
            "SELECT * FROM goal_events WHERE goal=? AND seq>? ORDER BY seq LIMIT 500",(ident,after))]

def command(db,ident,action):
    with db.tx() as c:
        row=c.execute("SELECT * FROM goals WHERE id=?",(ident,)).fetchone()
        if not row: raise KeyError("Goal not found")
        status=row["status"]
        transitions={"activate":{"draft":"active"},"pause":{"active":"paused"},"resume":{"paused":"active"},
                     "cancel":{"draft":"cancelled","active":"cancelled","paused":"cancelled","blocked":"cancelled"}}
        target=transitions.get(action,{}).get(status)
        if not target: raise Conflict("Invalid goal transition")
        c.execute("UPDATE goals SET status=?,updated=? WHERE id=?",(target,time.time(),ident))
        event(c,ident,"goal_"+action,{"status":target,"in_flight_job":row["job"]})
    return get(db,ident)

def tick(execution,now=None):
    db=execution.db; now=time.time() if now is None else now
    jobs=[]
    with db.tx() as c:
        for r in c.execute("SELECT * FROM goals WHERE status='active' AND due<=? ORDER BY due,id LIMIT 100",(now,)).fetchall():
            ident=r["id"]; plan=decode(r["plan"]); step=r["step"]; cycle=r["cycle"]; job=r["job"]
            if job:
                j=c.execute("SELECT status FROM jobs WHERE id=?",(job,)).fetchone()
                if j["status"] not in TERMINAL: continue
                denied=c.execute("SELECT 1 FROM tasks WHERE job=? AND approval=0",(job,)).fetchone()
                if j["status"]!="completed" or denied:
                    c.execute("UPDATE goals SET status='blocked',updated=? WHERE id=?",(now,ident))
                    event(c,ident,"step_blocked",{"job":job,"step":step,"status":"approval_denied" if denied else j["status"]},now)
                    continue
                event(c,ident,"step_completed",{"job":job,"step":step,"cycle":cycle},now)
                step+=1
                if step>=len(plan):
                    event(c,ident,"cycle_completed",{"cycle":cycle},now)
                    if r["interval"] is None:
                        c.execute("UPDATE goals SET status='completed',step=?,job=NULL,updated=? WHERE id=?",(step,now,ident))
                    else:
                        interval=r["interval"]; due=r["due"]+(math.floor((now-r["due"])/interval)+1)*interval
                        c.execute("UPDATE goals SET step=0,cycle=cycle+1,job=NULL,due=?,updated=? WHERE id=?",(due,now,ident))
                    continue
                c.execute("UPDATE goals SET step=?,job=NULL,updated=? WHERE id=?",(step,now,ident))
            item=plan[step]
            try:
                w=_workflow(c,item["name"],item["version"])
                if w.digest!=item["digest"]: raise Conflict("Plan version changed")
                effects=execution.effects(w)
            except (ValueError,PermissionError,KeyError,Conflict):
                c.execute("UPDATE goals SET status='blocked',updated=? WHERE id=?",(now,ident))
                event(c,ident,"policy_blocked",{"step":step},now)
                continue
            job=db._submit(c,w,item["inputs"],effects)
            c.execute("UPDATE goals SET job=?,updated=? WHERE id=?",(job,now,ident))
            event(c,ident,"step_submitted",{"step":step,"cycle":cycle,"job":job},now)
            jobs.append(job)
    return jobs

def propose(execution,data):
    """Submit an optional model-backed planning job. Its output never runs automatically."""
    objective=_text(data["objective"],8000)
    from .providers import PROVIDERS
    provider=data["provider"]; model=_text(data["model"],200)
    if provider not in PROVIDERS: raise ValueError("Unknown provider")
    # Only registered definitions and input contracts, never inputs/secret values.
    inventory=[]
    for w in execution.db.workflows():
        inventory.append({k:w[k] for k in ("name","version","description","input_schema") if k in w})
    inventory=inventory[:100]
    if len(encode(inventory))>100_000: raise ValueError("Workflow catalog too large for automatic planner")
    schema={"type":"object","properties":{
        "title":{"type":"string"},"objective":{"type":"string"},"steps":{"type":"array","items":{"type":"object","properties":{
        "name":{"type":"string"},"version":{"type":"string"},"inputs":{"type":"object"}},"required":["name","version","inputs"],"additionalProperties":False}}},
        "required":["title","objective","steps"],"additionalProperties":False}
    w=Workflow.parse({"name":"goal-planner-"+uuid.uuid4().hex,"version":"1","description":"Reviewed goal plan proposal",
        "nodes":[{"id":"draft","kind":"agent","config":{"models":[{"provider":provider,"model":model,"max_output":4096}],"tools":[],
        "system":"Propose a goal plan as JSON matching the requested schema. Use only registered workflow versions, never invent credentials, and do not claim anything has executed. If the goal cannot be represented, return an empty steps list.",
        "prompt":{"$ref":"inputs.request"},"output_schema":schema}}]})
    # Do not register ephemeral planner workflows in the task catalog.
    with execution.db.tx() as c:
        ident=execution.db._submit(c,w,{"request":encode({"objective":objective,"workflows":inventory,"schema":schema})},execution.effects(w))
    return {"id":ident}
