"""Transactional SQLite control plane with fenced, expiring leases per node."""
from __future__ import annotations
import sqlite3
import time
import uuid
import math
from contextlib import contextmanager
from pathlib import Path
from ..store import encode, clone
from .spec import Workflow, predicate, resolve, MissingReference
import json

def decode(value):
    return json.loads(value) if value is not None else None

class Conflict(RuntimeError):
    pass

TERMINAL={"completed","failed","cancelled","attention"}
FINISHED={"done","skipped","failed","cancelled","attention"}

class Database:
    def __init__(self,path):
        self.path=str(path)
        if self.path==":memory:":
            raise ValueError("Control plane requires a durable file path")
        with self.connect() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript("""
            CREATE TABLE IF NOT EXISTS workflows(name TEXT, version TEXT, digest TEXT, spec TEXT,
              PRIMARY KEY(name,version));
            CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, name TEXT, version TEXT, spec TEXT NOT NULL,
              inputs TEXT NOT NULL, status TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS tasks(job TEXT, node TEXT, state TEXT NOT NULL,
              attempt INTEGER NOT NULL DEFAULT 0, available REAL NOT NULL DEFAULT 0,
              token TEXT, owner TEXT, expiry REAL, output TEXT, error TEXT, approval INTEGER,
              effect TEXT NOT NULL, PRIMARY KEY(job,node), FOREIGN KEY(job) REFERENCES jobs(id));
            CREATE INDEX IF NOT EXISTS tasks_queue ON tasks(state,available);
            CREATE TABLE IF NOT EXISTS trace(seq INTEGER PRIMARY KEY AUTOINCREMENT, job TEXT NOT NULL,
              at REAL NOT NULL, node TEXT, event TEXT NOT NULL, detail TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS submissions(scope TEXT NOT NULL, key TEXT NOT NULL, digest TEXT NOT NULL, job TEXT NOT NULL, PRIMARY KEY(scope,key), FOREIGN KEY(job) REFERENCES jobs(id));
            CREATE INDEX IF NOT EXISTS submissions_run ON submissions(scope,job);
            CREATE TABLE IF NOT EXISTS messages(scope TEXT,thread TEXT,request_key TEXT,parent TEXT,message TEXT,job TEXT UNIQUE REFERENCES jobs(id),PRIMARY KEY(scope,request_key));
            CREATE INDEX IF NOT EXISTS thread_messages ON messages(scope,thread);
            CREATE TABLE IF NOT EXISTS schedules(id TEXT PRIMARY KEY, name TEXT, version TEXT, inputs TEXT,
              interval REAL NOT NULL, next_at REAL NOT NULL, enabled INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS memories(scope TEXT, key TEXT, content TEXT, vector TEXT,
              PRIMARY KEY(scope,key));
            """)
            from .goals import SCHEMA as GOAL_SCHEMA
            from .personal import SCHEMA as PERSONAL_SCHEMA
            from .vault import SCHEMA as VAULT_SCHEMA
            from .skills import SCHEMA as SKILL_SCHEMA
            c.executescript(GOAL_SCHEMA+PERSONAL_SCHEMA+VAULT_SCHEMA+SKILL_SCHEMA)
    @contextmanager
    def connect(self):
        c=sqlite3.connect(self.path,timeout=15,isolation_level=None)
        c.row_factory=sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA busy_timeout=15000")
        try: yield c
        finally: c.close()
    @contextmanager
    def tx(self):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            try: yield c
            except BaseException:
                c.rollback()
                raise
            else: c.commit()
    def event(self,c,job,node,event,detail=None):
        c.execute("INSERT INTO trace(job,at,node,event,detail) VALUES(?,?,?,?,?)",
                  (job,time.time(),node,event,encode(detail or {})))
    def _register(self,c,w:Workflow):
        d=w.document
        row=c.execute("SELECT digest FROM workflows WHERE name=? AND version=?",(d["name"],d["version"])).fetchone()
        if row and row["digest"]!=w.digest:
            raise Conflict("Version already exists with different content; increment version")
        c.execute("INSERT OR IGNORE INTO workflows VALUES(?,?,?,?)",(d["name"],d["version"],w.digest,encode(d)))
        return w.digest
    def register(self,w:Workflow):
        with self.tx() as c: return self._register(c,w)
    def workflows(self):
        with self.connect() as c:
            return [decode(r["spec"]) for r in c.execute("SELECT spec FROM workflows ORDER BY name,version")]
    def workflow(self,name,version):
        with self.connect() as c:
            row=c.execute("SELECT spec FROM workflows WHERE name=? AND version=?",(name,version)).fetchone()
        if not row: raise KeyError("Workflow version not found")
        return Workflow.parse(decode(row["spec"]))
    def _submit(self,c,w,inputs,effects,job=None):
        w.validate_inputs(inputs)
        job=job or uuid.uuid4().hex
        now=time.time()
        d=w.document
        c.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?)",
                  (job,d["name"],d["version"],encode(d),encode(inputs),"queued",now,now))
        for n in w.nodes:
            effect=effects.get(n["id"],"read")
            if effect not in {"read","write"}: raise ValueError("Invalid effect")
            c.execute("INSERT INTO tasks(job,node,state,effect) VALUES(?,?,?,?)",
                      (job,n["id"],"waiting",effect))
        self.event(c,job,None,"submitted",{"workflow":d["name"],"version":d["version"]})
        return job
    def submit(self,w,inputs,effects,*,key=None,scope="api"):
        if key is not None and (not isinstance(key,str) or not 1<=len(key)<=128):
            raise ValueError("Invalid idempotency key")
        w.validate_inputs(inputs)
        import hashlib
        fingerprint=hashlib.sha256(encode([w.digest,inputs]).encode()).hexdigest()
        with self.tx() as c:
            if key is not None:
                row=c.execute("SELECT digest,job FROM submissions WHERE scope=? AND key=?",(scope,key)).fetchone()
                if row:
                    if row["digest"]!=fingerprint: raise Conflict("Idempotency key reused with different payload")
                    return row["job"]
            self._register(c,w)
            job=self._submit(c,w,inputs,effects)
            if key is not None:
                c.execute("INSERT INTO submissions VALUES(?,?,?,?)",(scope,key,fingerprint,job))
            return job
    def _rows(self,c,job):
        return {r["node"]:dict(r) for r in c.execute("SELECT * FROM tasks WHERE job=?",(job,))}
    def _context(self,record,rows):
        return {"inputs":decode(record["inputs"]),"outputs":{n:decode(v["output"]) for n,v in rows.items() if v["state"]=="done"}}
    def _refresh(self,c,record,now):
        job=record["id"]
        if record["status"] in TERMINAL: return
        w=decode(record["spec"])
        rows=self._rows(c,job)
        nodes={n["id"]:n for n in w["nodes"]}
        for name,row in rows.items():
            if row["state"]=="running" and row["expiry"]<=now:
                # Never automatically replay a possibly side-effecting operation.
                state=("attention" if row["effect"]=="write" else
                       "waiting" if row["attempt"]<nodes[name]["retry"].get("attempts",1) else "failed")
                c.execute("UPDATE tasks SET state=?,token=NULL,owner=NULL,expiry=NULL,error=? WHERE job=? AND node=?",
                          (state,"Worker lease expired",job,name))
                self.event(c,job,name,"lease_expired",{"state":state})
        while True:
            changed=False
            rows=self._rows(c,job)
            ctx=self._context(record,rows)
            for name,row in rows.items():
                if row["state"]!="waiting": continue
                n=nodes[name]
                parents=[rows[d]["state"] for d in n["needs"]]
                if not all(x in FINISHED for x in parents): continue
                if any(x in ("failed","attention","cancelled") for x in parents):
                    state="skipped"; reason="dependency_failed"
                elif n["join"]=="all" and any(x!="done" for x in parents):
                    state="skipped"; reason="dependency_skipped"
                else:
                    try:
                        accepted=predicate(n["when"],ctx) if "when" in n else True
                    except (ValueError,KeyError,TypeError):
                        state="failed"; reason="invalid_condition"
                    else:
                        if not accepted: state="skipped"; reason="condition_false"
                        elif row["approval"]==0: state="skipped"; reason="approval_denied"
                        elif (n.get("approval") or row["effect"]=="write") and row["approval"] is None:
                            state="approval"; reason="human_required"
                        else: state="ready"; reason="dependencies_satisfied"
                c.execute("UPDATE tasks SET state=? WHERE job=? AND node=?",(state,job,name))
                self.event(c,job,name,state,{"reason":reason})
                changed=True
            if not changed: break
        states={r["state"] for r in self._rows(c,job).values()}
        if "running" in states or "ready" in states: status="running"
        elif "approval" in states: status="paused"
        elif "attention" in states: status="attention"
        elif "failed" in states: status="failed"
        elif states<=FINISHED: status="completed"
        else: status="queued"
        if record["status"]!=status:
            c.execute("UPDATE jobs SET status=?,updated=? WHERE id=?",(status,now,job))
            self.event(c,job,None,"job_status",{"status":status})
    def claim(self,owner,lease=30):
        if lease<=0: raise ValueError("lease must be positive")
        now=time.time()
        with self.tx() as c:
            for job in list(c.execute("SELECT * FROM jobs WHERE status NOT IN ('completed','failed','cancelled','attention') ORDER BY created")):
                self._refresh(c,job,now)
            row=c.execute("""SELECT t.*,j.spec,j.inputs FROM tasks t JOIN jobs j ON j.id=t.job
                          WHERE t.state='ready' AND t.available<=? AND j.status='running'
                          ORDER BY t.available,j.created,t.node LIMIT 1""",(now,)).fetchone()
            if not row: return None
            token=uuid.uuid4().hex
            c.execute("UPDATE tasks SET state='running',attempt=attempt+1,token=?,owner=?,expiry=? WHERE job=? AND node=?",
                      (token,owner,now+lease,row["job"],row["node"]))
            self.event(c,row["job"],row["node"],"claimed",{"attempt":row["attempt"]+1,"owner":owner})
            node=next(n for n in decode(row["spec"])["nodes"] if n["id"]==row["node"])
            record=c.execute("SELECT inputs FROM jobs WHERE id=?",(row["job"],)).fetchone()
            context=self._context(record,self._rows(c,row["job"]))
            return {"job":row["job"],"node":node,"token":token,"attempt":row["attempt"]+1,"context":context,
                    "effect":row["effect"],"operation_id":f'{row["job"]}:{row["node"]}'}
    def heartbeat(self,claim,lease):
        now=time.time()
        with self.tx() as c:
            cur=c.execute("UPDATE tasks SET expiry=? WHERE job=? AND node=? AND token=? AND state='running' AND expiry>?",
                  (now+lease,claim["job"],claim["node"]["id"],claim["token"],now))
            return cur.rowcount==1
    def finish(self,claim,output=None,error=None,uncertain=False,retryable=True):
        now=time.time(); job=claim["job"]; n=claim["node"]
        with self.tx() as c:
            row=c.execute("SELECT * FROM tasks WHERE job=? AND node=?",(job,n["id"])).fetchone()
            if not row or row["token"]!=claim["token"] or row["state"]!="running" or row["expiry"]<=now:
                raise Conflict("Stale execution lease; result rejected")
            if error is None: state="done"
            elif row["effect"]=="write" and uncertain: state="attention"
            elif retryable and row["effect"]=="read" and row["attempt"]<n["retry"].get("attempts",1): state="waiting"
            else: state="failed"
            delay=n["retry"].get("delay",.5)*2**(row["attempt"]-1) if state=="waiting" else 0
            c.execute("UPDATE tasks SET state=?,output=?,error=?,token=NULL,owner=NULL,expiry=NULL,available=? WHERE job=? AND node=?",
                      (state,encode(output) if state=="done" else None,error,now+delay,job,n["id"]))
            self.event(c,job,n["id"],"finished",{"state":state,"attempt":row["attempt"],"error":error})
            self._refresh(c,c.execute("SELECT * FROM jobs WHERE id=?",(job,)).fetchone(),now)
    def decide(self,job,node,allow):
        if type(allow) is not bool: raise ValueError("allow must be boolean")
        with self.tx() as c:
            row=c.execute("SELECT approval,state FROM tasks WHERE job=? AND node=?",(job,node)).fetchone()
            if not row or row["state"]!="approval": raise Conflict("Task is not awaiting approval")
            c.execute("UPDATE tasks SET approval=?,state='waiting' WHERE job=? AND node=?",(int(allow),job,node))
            self.event(c,job,node,"approval_decided",{"allow":allow})
            self._refresh(c,c.execute("SELECT * FROM jobs WHERE id=?",(job,)).fetchone(),time.time())
    def cancel(self,job):
        with self.tx() as c:
            r=c.execute("SELECT status FROM jobs WHERE id=?",(job,)).fetchone()
            if not r: raise KeyError("Job not found")
            if r["status"] in TERMINAL: raise Conflict("Already terminal")
            if c.execute("SELECT 1 FROM tasks WHERE job=? AND state='running'",(job,)).fetchone():
                raise Conflict("Wait for active tasks; cancellation cannot roll back external work")
            c.execute("UPDATE tasks SET state='cancelled' WHERE job=? AND state NOT IN ('done','failed','skipped','attention')",(job,))
            c.execute("UPDATE jobs SET status='cancelled',updated=? WHERE id=?",(time.time(),job))
            self.event(c,job,None,"cancelled")
    def submission_count(self,scope):
        with self.connect() as c:
            return c.execute("SELECT count(*) FROM submissions WHERE scope=?",(scope,)).fetchone()[0]
    def owns_run(self,scope,job):
        with self.connect() as c:
            return c.execute("SELECT 1 FROM submissions WHERE scope=? AND job=?",(scope,job)).fetchone() is not None
    def job(self,job):
        with self.connect() as c:
            r=c.execute("SELECT * FROM jobs WHERE id=?",(job,)).fetchone()
            if not r: raise KeyError("Job not found")
            result=dict(r); result["inputs"]=decode(result["inputs"]); result["spec"]=decode(result["spec"])
            rows=self._rows(c,job)
            result["tasks"]=[{"node":x["node"],"state":x["state"],"attempt":x["attempt"],
                              "output":decode(x["output"]),"error":x["error"],"effect":x["effect"],
                              "approval":x["approval"]} for x in rows.values()]
            context=self._context(r,rows)
            for task in result["tasks"]:
                if task["state"]=="approval":
                    node=next(n for n in result["spec"]["nodes"] if n["id"]==task["node"])
                    try: task["review"]=resolve(node["config"],context)
                    except (KeyError,ValueError,TypeError): task["review_error"]="Unable to resolve arguments"
            return result
    def jobs(self,limit=100):
        with self.connect() as c:
            return [dict(r) for r in c.execute("SELECT id,name,version,status,created,updated FROM jobs ORDER BY created DESC LIMIT ?",(min(200,max(1,limit)),))]
    def events(self,job,after=0,limit=500):
        with self.connect() as c:
            return [dict(seq=r["seq"],at=r["at"],node=r["node"],event=r["event"],detail=decode(r["detail"]))
                    for r in c.execute("SELECT * FROM trace WHERE job=? AND seq>? ORDER BY seq LIMIT ?",(job,after,min(1000,max(1,limit))))]
    def metric_counts(self):
        with self.connect() as c:
            return {"jobs":{r[0]:r[1] for r in c.execute("SELECT status,count(*) FROM jobs GROUP BY status")},
                    "tasks":{r[0]:r[1] for r in c.execute("SELECT state,count(*) FROM tasks GROUP BY state")}}
    def remember(self,scope,key,content,vector=None):
        if vector is not None and (not isinstance(vector,list) or not vector or len(vector)>8192 or
                                   any(type(x) not in (int,float) or not math.isfinite(x) for x in vector)):
            raise ValueError("Invalid embedding")
        with self.tx() as c:
            c.execute("INSERT INTO memories VALUES(?,?,?,?) ON CONFLICT(scope,key) DO UPDATE SET content=excluded.content,vector=excluded.vector",
                      (scope,key,encode(content),encode(vector) if vector else None))
    def search(self,scope,query,vector=None,limit=10):
        if vector is not None and (not isinstance(vector,list) or not vector or len(vector)>8192 or
                                   any(type(x) not in (int,float) or not math.isfinite(x) for x in vector)):
            raise ValueError("Invalid embedding")
        tokens=set(str(query).casefold().split())
        with self.connect() as c:
            scores=[]
            for row in c.execute("SELECT * FROM memories WHERE scope=?",(scope,)):
                v=decode(row["vector"])
                if vector is not None and v and len(v)==len(vector):
                    norm=math.sqrt(sum(x*x for x in v))*math.sqrt(sum(x*x for x in vector))
                    score=sum(a*b for a,b in zip(v,vector))/norm if norm else 0
                else: score=sum(t in (row["key"]+" "+row["content"]).casefold() for t in tokens)
                if score>0: scores.append({"key":row["key"],"content":decode(row["content"]),"score":score})
            return sorted(scores,key=lambda x:(-x["score"],x["key"]))[:max(1,min(limit,100))]
    def schedule(self,w,inputs,interval,*,first_at=None):
        if type(interval) not in (int,float) or not 5<=interval<=86400*365: raise ValueError("Invalid schedule interval")
        w.validate_inputs(inputs)
        self.register(w)
        ident=uuid.uuid4().hex
        with self.tx() as c:
            c.execute("INSERT INTO schedules VALUES(?,?,?,?,?,?,1)",(ident,w.document["name"],w.document["version"],encode(inputs),interval,first_at if first_at is not None else time.time()+interval))
        return ident
    def schedules(self):
        with self.connect() as c:
            return [dict(r) for r in c.execute("SELECT * FROM schedules ORDER BY next_at")]
    def disable_schedule(self,ident):
        with self.tx() as c:
            if not c.execute("UPDATE schedules SET enabled=0 WHERE id=?",(ident,)).rowcount:
                raise KeyError("Schedule not found")
    def tick(self,effect_resolver):
        now=time.time(); jobs=[]
        with self.tx() as c:
            for s in c.execute("SELECT * FROM schedules WHERE enabled=1 AND next_at<=?",(now,)).fetchall():
                d=c.execute("SELECT spec FROM workflows WHERE name=? AND version=?",(s["name"],s["version"])).fetchone()
                w=Workflow.parse(decode(d["spec"]))
                try: effects=effect_resolver(w)
                except (ValueError,KeyError,PermissionError):
                    c.execute("UPDATE schedules SET enabled=0 WHERE id=?",(s["id"],))
                    continue
                jobs.append(self._submit(c,w,decode(s["inputs"]),effects))
                # Coalesce missed ticks rather than creating an unbounded backlog.
                next_at=s["next_at"]+(math.floor((now-s["next_at"])/s["interval"])+1)*s["interval"]
                c.execute("UPDATE schedules SET next_at=? WHERE id=?",(next_at,s["id"]))
        return jobs
