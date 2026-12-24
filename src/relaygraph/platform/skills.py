"""Discoverable, signed workflow bundles. Declarative only, never plugin Python."""
import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import time
from pathlib import Path
from .db import decode,Conflict
from .spec import Workflow,check_id
from ..store import encode

SCHEMA = """CREATE TABLE IF NOT EXISTS skill_bundles(
 publisher TEXT NOT NULL, name TEXT NOT NULL, version TEXT NOT NULL,
 digest TEXT NOT NULL, manifest TEXT NOT NULL, installed REAL NOT NULL,
 PRIMARY KEY(publisher,name,version));"""

def keys():
    config=json.loads(os.getenv("RELAYGRAPH_SKILL_KEYS","{}")); result={}
    for publisher,key_env in config.items():
        check_id(publisher)
        key=os.environ.get(key_env,"")
        if len(key)<32: raise ValueError("Skill signing key missing or weak")
        result[publisher]=key
    for publisher,key_env in json.loads(os.getenv("RELAYGRAPH_SKILL_PUBLIC_KEYS","{}")).items():
        check_id(publisher)
        if publisher in result: raise ValueError("Duplicate skill publisher")
        public=os.environ.get(key_env)
        if not public: raise ValueError("Skill public key missing")
        result[publisher]={"ed25519":public}
    return result

def ed_signature(manifest,private_key):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    key=Ed25519PrivateKey.from_private_bytes(base64.b64decode(private_key,validate=True))
    return "ed25519:"+base64.b64encode(key.sign(encode(manifest).encode())).decode()

def trusted_signature(manifest,sig,key):
    if not isinstance(sig,str): return False
    if isinstance(key,dict):
        try:
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
            if not sig.startswith("ed25519:"):return False
            public=Ed25519PublicKey.from_public_bytes(base64.b64decode(key["ed25519"],validate=True))
            public.verify(base64.b64decode(sig[8:],validate=True),encode(manifest).encode())
            return True
        except Exception:return False
    return isinstance(key,str) and hmac.compare_digest(signature(manifest,key),sig)

def signature(manifest,key):
    if not isinstance(key,str) or len(key)<32: raise ValueError("Strong signing key required")
    return hmac.new(key.encode(),encode(manifest).encode(),hashlib.sha256).hexdigest()

def verify(bundle,trust):
    if not isinstance(bundle,dict) or set(bundle)!={"manifest","signature"}: raise ValueError("Invalid signed bundle")
    m=bundle["manifest"]
    if not isinstance(m,dict) or set(m)!={"publisher","name","version","description","workflows"}: raise ValueError("Invalid skill manifest")
    check_id(m["publisher"]);check_id(m["name"])
    if not isinstance(m["version"],str) or not 1<=len(m["version"])<=80 or not isinstance(m["description"],str) or len(m["description"])>2000:
        raise ValueError("Invalid skill metadata")
    key=trust.get(m["publisher"])
    if key is None or not trusted_signature(m,bundle["signature"],key):
        raise PermissionError("Untrusted skill publisher or invalid signature")
    if not isinstance(m["workflows"],list) or not 1<=len(m["workflows"])<=30 or len(encode(m).encode())>1_000_000: raise ValueError("Skill bundle size")
    workflows=[Workflow.parse(w) for w in m["workflows"]]
    if len({(w.document["name"],w.document["version"]) for w in workflows})!=len(workflows): raise ValueError("Duplicate skill workflow")
    return m,workflows

def install(execution,bundle,trust=None):
    m,workflows=verify(bundle,keys() if trust is None else trust)
    for w in workflows: execution.effects(w)
    digest=hashlib.sha256(encode(m).encode()).hexdigest()
    with execution.db.tx() as c:
        row=c.execute("SELECT digest FROM skill_bundles WHERE publisher=? AND name=? AND version=?",
                      (m["publisher"],m["name"],m["version"])).fetchone()
        if row and row["digest"]!=digest: raise Conflict("Skill version already exists")
        for w in workflows: execution.db._register(c,w)
        c.execute("INSERT OR IGNORE INTO skill_bundles VALUES(?,?,?,?,?,?)",
                  (m["publisher"],m["name"],m["version"],digest,encode(m),time.time()))
    return {"name":m["name"],"version":m["version"],"digest":digest,"workflows":len(workflows)}

def discover(db):
    with db.connect() as c:
        return [{**dict(r),"manifest":decode(r["manifest"])} for r in c.execute("SELECT * FROM skill_bundles ORDER BY installed DESC LIMIT 200")]

def main(argv=None):
    p=argparse.ArgumentParser(prog="relaygraph-skill")
    p.add_argument("manifest");p.add_argument("output");p.add_argument("--key-env",default="RELAYGRAPH_SKILL_SIGNING_KEY");p.add_argument("--ed25519",action="store_true")
    a=p.parse_args(argv);m=json.loads(Path(a.manifest).read_text())
    key=os.environ[a.key_env]
    if a.ed25519:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        private=Ed25519PrivateKey.from_private_bytes(base64.b64decode(key,validate=True))
        public=base64.b64encode(private.public_key().public_bytes_raw()).decode()
        payload={"manifest":m,"signature":ed_signature(m,key)}
        verify(payload,{m["publisher"]:{"ed25519":public}})
    else:
        payload={"manifest":m,"signature":signature(m,key)}
        verify(payload,{m["publisher"]:key})
    with Path(a.output).open("x") as f: json.dump(payload,f,indent=2)
