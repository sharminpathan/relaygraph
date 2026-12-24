"""Saved assistants and durable conversations backed by ordinary queue jobs."""
import uuid
from .db import Conflict, decode
from .spec import Workflow
from .providers import PROVIDERS

SCHEMA={"type":"object","properties":{"message":{"type":"string"},"history":{"type":"array","items":{"type":"object"}}},"required":["message"],"additionalProperties":False}

def build(data):
    provider=data["provider"]
    if provider not in PROVIDERS or not isinstance(data["model"],str) or not data["model"].strip():
        raise ValueError("Select a model")
    system=data.get("instructions","You are a helpful assistant.")
    if not isinstance(system,str) or not 1<=len(system)<=12000: raise ValueError("Invalid instructions")
    from ..store import clone
    use_memory=data.get("personal_memory",False)
    if type(use_memory) is not bool: raise ValueError("Invalid memory setting")
    schema=clone(SCHEMA)
    if use_memory: schema["properties"]["personal_memory"]={"type":"array","items":{"type":"object"}}
    return Workflow.parse({"name":data["name"],"version":data["version"],"input_schema":schema,
        "description":system[:150],"nodes":[{"kind":"agent","id":"reply","config":{
            "system":system,"models":[{"provider":provider,"model":data["model"]}],
            "tools":data.get("tools",[]),"prompt":{"$ref":"inputs.message"},"conversation":True,**({"personal_memory":True} if use_memory else {})}}]})

def offline():
    return Workflow.parse({"name":"notes-organizer","version":"1","input_schema":SCHEMA,
        "description":"Group notes by lines beginning with TODO, Decision or Question. Runs locally without a model.",
        "nodes":[{"kind":"transform","id":"reply","config":{"op":"notes","message":{"$ref":"inputs.message"}}}]})

def organize(message):
    groups={}
    for line in message.splitlines():
        line=line.strip().lstrip("-• ").strip()
        if not line: continue
        prefix,_,body=line.partition(":")
        title={"todo":"Action items","action":"Action items","decision":"Decisions","question":"Open questions"}.get(prefix.lower().strip()) if _ and body.strip() else None
        groups.setdefault(title or ("Open questions" if line.endswith("?") else "Notes"),[]).append(body.strip() if title else line)
    return {"text":"\n\n".join(k+"\n"+"\n".join("• "+item for item in dict.fromkeys(v)) for k,v in groups.items())}

def assistant(w):
    return len(w.nodes)==1 and w.nodes[0]["id"]=="reply" and (w.nodes[0]["config"].get("conversation") is True or w.digest==offline().digest)

def allowed(w,access):
    if access and (w.document["name"],w.document["version"]) not in access.workflows:
        raise PermissionError()
    if not assistant(w): raise ValueError("Select an assistant")

def turns(c,scope,thread,limit=100):
    rows=c.execute("""SELECT m.thread,m.message,m.job,j.name,j.version,j.status,t.output,t.error
        FROM messages m JOIN jobs j ON m.job=j.id JOIN tasks t ON t.job=m.job AND t.node='reply'
        WHERE m.scope=? AND m.thread=? ORDER BY m.rowid DESC LIMIT ?""",(scope,thread,limit)).fetchall()
    return [{**dict(r),"output":(decode(r["output"]) or {}).get("text","")} for r in reversed(rows)]

def dispatch(execution,access,method,parts,data=None):
    db=execution.db
    scope=access.scope if access else "api"
    if parts==["api","assistants"]:
        if method=="POST":
            if access: raise PermissionError()
            w=build(data)
            execution.effects(w)
            return {"digest":db.register(w)}
        result=[]
        for doc in db.workflows():
            if access and (doc["name"],doc["version"]) not in access.workflows: continue
            if assistant(Workflow.parse(doc)): result.append(doc)
        return result
    if method=="GET":
        with db.connect() as c:
            if len(parts)==2:
                rows=c.execute("""SELECT m.thread,m.message,j.name,j.version,j.status FROM messages m
                    JOIN jobs j ON j.id=m.job WHERE m.rowid IN (SELECT max(rowid) FROM messages
                    WHERE scope=? GROUP BY thread) ORDER BY m.rowid DESC LIMIT 100""",(scope,))
                return [dict(r) for r in rows if not access or (r["name"],r["version"]) in access.workflows]
            if len(parts)!=3: raise KeyError()
            history=turns(c,scope,parts[2])
            if not history: raise KeyError()
            allowed(db.workflow(history[0]["name"],history[0]["version"]),access)
            return history
    if len(parts)!=2: raise KeyError()
    w=db.workflow(data["name"],data["version"])
    allowed(w,access)
    effects=execution.effects(w)
    message=data["message"]
    if not isinstance(message,str) or not message.strip() or len(message)>16000: raise ValueError()
    key=data.get("key",uuid.uuid4().hex)
    if not isinstance(key,str) or not 1<=len(key)<=128: raise ValueError()
    thread=data.get("thread")
    if thread is not None and (not isinstance(thread,str) or not thread): raise ValueError()
    with db.tx() as c:
        old=c.execute("""SELECT m.*,j.name,j.version FROM messages m JOIN jobs j ON j.id=m.job
                         WHERE scope=? AND request_key=?""",(scope,key)).fetchone()
        if old:
            if (old["name"],old["version"],old["message"],old["parent"])!=(data["name"],data["version"],message,thread):
                raise Conflict("Request key already used")
            return {"id":old["job"],"thread":old["thread"]}
        history=turns(c,scope,thread,8) if thread else []
        if thread and not history: raise KeyError()
        if history:
            last=history[-1]
            if (last["name"],last["version"])!=(data["name"],data["version"]): raise Conflict("Start a new conversation to change assistants")
            if last["status"] in ("running","queued","paused"): raise Conflict("Wait for the previous reply")
        inputs={"message":message,"history":[{"user":r["message"][:4000],"assistant":r["output"][:4000]} for r in history if r["status"]=="completed"]}
        if w.nodes[0]["config"].get("personal_memory") is True:
            from .personal import relevant
            inputs["personal_memory"]=relevant(c,scope,message)
        job=db._submit(c,w,inputs,effects)
        ident=thread or uuid.uuid4().hex
        c.execute("INSERT INTO messages VALUES(?,?,?,?,?,?)",(scope,ident,key,thread,message,job))
        c.execute("INSERT INTO submissions VALUES(?,?,?,?)",(scope,"chat:"+uuid.uuid4().hex,w.digest,job))
        return {"thread":ident,"id":job}
