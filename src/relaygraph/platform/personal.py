"""Explicit, scoped personal memory. No automatic model writes or cross-scope search."""
import re
import time
from .db import decode
from ..store import encode

SCHEMA = """
CREATE TABLE IF NOT EXISTS personal_memory(
 scope TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL, updated REAL NOT NULL,
 PRIMARY KEY(scope,key));
"""
def list_memory(db,scope):
    with db.connect() as c:
        return [{**dict(r),"value":decode(r["value"])} for r in c.execute(
            "SELECT key,value,updated FROM personal_memory WHERE scope=? ORDER BY updated DESC LIMIT 200",(scope,))]

def write(db,scope,data):
    key=data["key"]
    if not isinstance(key,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_. :-]{0,79}",key): raise ValueError("Invalid memory key")
    with db.tx() as c:
        if data.get("action")=="forget":
            if set(data)!={"key","action"}: raise ValueError("Invalid forget")
            c.execute("DELETE FROM personal_memory WHERE scope=? AND key=?",(scope,key))
            return {"forgotten":key}
        value=data["value"]
        if set(data)-{"key","value","action"} or data.get("action","remember")!="remember" or not isinstance(value,str) or not value.strip() or len(value)>4000:
            raise ValueError("Invalid memory value")
        existing=c.execute("SELECT 1 FROM personal_memory WHERE scope=? AND key=?",(scope,key)).fetchone()
        if not existing and c.execute("SELECT count(*) FROM personal_memory WHERE scope=?",(scope,)).fetchone()[0]>=200:
            raise ValueError("Memory storage limit reached")
        c.execute("INSERT INTO personal_memory VALUES(?,?,?,?) ON CONFLICT(scope,key) DO UPDATE SET value=excluded.value,updated=excluded.updated",
                  (scope,key,encode(value),time.time()))
    return {"remembered":key}

def relevant(c,scope,query,limit=8):
    terms=set(re.findall(r"\w+",query.lower()))
    results=[]
    for r in c.execute("SELECT key,value,updated FROM personal_memory WHERE scope=?",(scope,)):
        value=decode(r["value"]); tokens=set(re.findall(r"\w+",(r["key"]+" "+value).lower()))
        score=len(terms&tokens)
        # Explicit preferences are usable even without exact lexical match.
        if score or r["key"].lower().startswith("preference"):
            results.append((score,r["updated"],{"key":r["key"],"value":value[:1000]}))
    return [v for _,__,v in sorted(results,key=lambda x:(-x[0],-x[1],x[2]["key"]))[:limit]]
