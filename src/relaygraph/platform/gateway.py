"""Narrow, signed event ingress. No arbitrary workflows or approval capability."""
import hashlib
import hmac
import json
import re
import time
from dataclasses import dataclass

@dataclass(frozen=True)
class Webhook:
    name: str
    version: str
    secret: str

def load_webhooks(config, environ):
    hooks={}
    for alias, cfg in config.items():
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}",alias):
            raise ValueError("Invalid webhook alias")
        secret=environ.get(cfg["secret_env"],"")
        if len(secret)<32:
            raise ValueError("Webhook secret must have at least 32 characters")
        hooks[alias]=Webhook(cfg["name"],cfg["version"],secret)
    return hooks

def receive(execution, hooks, alias, headers, raw, now=None):
    hook=hooks.get(alias)
    if hook is None: raise KeyError("Unknown webhook")
    timestamp=headers.get("X-RelayGraph-Timestamp","")
    event=headers.get("X-RelayGraph-Event","")
    signature=headers.get("X-RelayGraph-Signature","")
    if not re.fullmatch(r"[0-9]{1,12}",timestamp) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}",event):
        raise PermissionError("Invalid signature")
    if abs((time.time() if now is None else now)-int(timestamp))>300:
        raise PermissionError("Expired signature")
    expected=hmac.new(hook.secret.encode(),(alias+"."+timestamp+"."+event+".").encode()+raw,hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature.encode(),("sha256="+expected).encode()):
        raise PermissionError("Invalid signature")
    data=json.loads(raw)
    if not isinstance(data,dict): raise ValueError("Expected JSON object")
    w=execution.db.workflow(hook.name,hook.version)
    return execution.submit(w,{"event":data,"event_id":event},key=event,scope="webhook:"+alias)

@dataclass(frozen=True)
class AgentAccess:
    token: str
    workflows: frozenset
    scope: str
    requests_per_minute: int = 120

def load_agents(config,environ):
    agents=[]
    for alias,cfg in config.items():
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}",alias):
            raise ValueError("Invalid agent alias")
        token=environ.get(cfg["token_env"],"")
        if len(token)<32: raise ValueError("Agent token must have at least 32 characters")
        workflows=cfg["workflows"]
        if not isinstance(workflows,list) or any(not isinstance(pair,list) or len(pair)!=2 or not all(isinstance(x,str) for x in pair) for pair in workflows):
            raise ValueError("Agent workflows must be name/version pairs")
        limit=cfg.get("requests_per_minute",120)
        if type(limit) is not int or not 1<=limit<=10000: raise ValueError("Invalid requests_per_minute")
        agents.append(AgentAccess(token,frozenset(map(tuple,workflows)),"agent:"+alias,limit))
    return agents
