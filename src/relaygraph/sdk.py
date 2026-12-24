"""Dependency-free authenticated client for the RelayGraph control plane."""
from __future__ import annotations
import json
import os
import time
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
from urllib.parse import urlsplit, quote

class APIError(RuntimeError):
    def __init__(self,status,message):
        self.status=status
        super().__init__(message)

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

class Client:
    def __init__(self,url=None,token=None,timeout=30):
        self.url=(url or os.getenv("RELAYGRAPH_URL","http://127.0.0.1:8765")).rstrip("/")
        self.token=token or os.getenv("RELAYGRAPH_API_TOKEN")
        p=urlsplit(self.url)
        if not p.hostname or p.username or p.password or p.query or p.fragment or p.path:
            raise ValueError("Expected an HTTP(S) origin")
        if p.scheme!="https" and not (p.scheme=="http" and p.hostname in ("localhost","127.0.0.1","::1")):
            raise ValueError("TLS required outside loopback")
        if not self.token: raise ValueError("An API token is required")
        self.timeout=timeout
        self.opener=build_opener(NoRedirect())
    def _request(self,path,body=None,key=None):
        headers={"Authorization":"Bearer "+self.token,"Accept":"application/json"}
        raw=None
        if body is not None:
            raw=json.dumps(body,allow_nan=False).encode()
            headers["Content-Type"]="application/json"
        if key is not None: headers["Idempotency-Key"]=key
        try:
            with self.opener.open(Request(self.url+path,data=raw,headers=headers),timeout=self.timeout) as response:
                return json.load(response)
        except HTTPError as e:
            e.close()
            raise APIError(e.code,"RelayGraph request failed (HTTP %d)"%e.code) from None
    def capabilities(self): return self._request("/api/capabilities")
    def usage(self): return self._request("/api/usage")
    def catalog(self): return self._request("/api/catalog")
    def templates(self): return self._request("/api/templates")
    def workflows(self): return self._request("/api/workflows")
    def register(self,workflow): return self._request("/api/workflows",{"workflow":workflow})
    def submit(self,name,version,inputs=None,*,key=None):
        return self._request("/api/jobs",{"name":name,"version":version,"inputs":{} if inputs is None else inputs},key)["id"]
    def submit_workflow(self,workflow,inputs=None,*,key=None):
        return self._request("/api/jobs",{"workflow":workflow,"inputs":{} if inputs is None else inputs},key)["id"]
    def jobs(self): return self._request("/api/jobs")
    def run(self,job): return self._request("/api/jobs/"+quote(job,safe=""))
    def events(self,job,after=0): return self._request("/api/jobs/"+quote(job,safe="")+"/events?after="+str(int(after)))
    def approve(self,job,node,allow=True): return self._request("/api/jobs/"+quote(job,safe="")+"/approve",{"node":node,"allow":allow})
    def cancel(self,job): return self._request("/api/jobs/"+quote(job,safe="")+"/cancel",{})
    def schedule(self,name,version,interval,inputs=None): return self._request("/api/schedules",{"name":name,"version":version,"interval":interval,"inputs":{} if inputs is None else inputs})["id"]
    def schedules(self): return self._request("/api/schedules")
    def disable_schedule(self,ident): return self._request("/api/schedules/"+quote(ident,safe="")+"/disable",{})
    def wait(self,job,*,timeout=60,poll=.2):
        if timeout<=0 or poll<=0: raise ValueError("Positive timeout and poll required")
        end=time.monotonic()+timeout
        while True:
            value=self.run(job)
            if value["status"] in {"completed","paused","failed","attention","cancelled"}: return value
            remaining=end-time.monotonic()
            if remaining<=0: raise TimeoutError("Run is still active; resume using its ID")
            time.sleep(min(poll,remaining))
    def assistants(self): return self._request("/api/assistants")
    def create_assistant(self,**config): return self._request("/api/assistants",config)
    def chat(self,name,version,message,*,thread=None,key=None):
        body={"name":name,"version":version,"message":message}
        if thread is not None: body["thread"]=thread
        if key is not None: body["key"]=key
        return self._request("/api/chats",body)
    def chats(self): return self._request("/api/chats")
    def history(self,thread): return self._request("/api/chats/"+quote(thread,safe=""))
    def goals(self): return self._request("/api/goals")
    def create_goal(self,plan): return self._request("/api/goals",plan)
    def goal(self,ident): return self._request("/api/goals/"+quote(ident,safe=""))
    def goal_events(self,ident,after=0): return self._request("/api/goals/"+quote(ident,safe="")+"/events?after="+str(int(after)))
    def goal_action(self,ident,action):
        if action not in ("activate","pause","resume","cancel"): raise ValueError("Invalid goal action")
        return self._request("/api/goals/"+quote(ident,safe="")+"/"+action,{})
    def propose_goal(self,objective,provider,model): return self._request("/api/goals/propose",{"objective":objective,"provider":provider,"model":model})
    def memories(self): return self._request("/api/personal-memory")
    def remember(self,key,value): return self._request("/api/personal-memory",{"key":key,"value":value})
    def forget(self,key): return self._request("/api/personal-memory",{"key":key,"action":"forget"})
    def skills(self): return self._request("/api/skills")
    def install_skill(self,bundle): return self._request("/api/skills",bundle)
    def artifacts(self,job):
        from .platform.artifacts import validate_records
        return [record for task in self.run(job)["tasks"] if isinstance(task["output"],dict)
                for record in validate_records(task["output"].get("artifacts",[]))]
    def propose_workflow(self,objective,provider,model):
        return self._request("/api/workflows/propose",{"objective":objective,"provider":provider,"model":model})
