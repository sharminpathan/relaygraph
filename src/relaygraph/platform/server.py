"""Authenticated, local-first HTTP control plane and bundled static Studio."""
from __future__ import annotations
import argparse
import asyncio
import hmac
import json
import os
from pathlib import Path
import secrets
import threading
import time
import sys
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlsplit, parse_qs
from .db import Database, Conflict
from .engine import Execution, Worker
from .spec import Workflow, SpecError
from .catalog import builtins, from_openapi
from .providers import provider_catalog
from .sdk_integrations import sdk_registry
from .templates import TEMPLATES
from .protocols import handle_mcp
from .gateway import load_webhooks, receive, load_agents
from .discovery import agent_openapi
from . import assistant, goals, personal, skills, designer

WEB=Path(__file__).with_name("web")
MAX_BODY=2_000_000

def create_server(execution,token,host="127.0.0.1",port=8765,*,webhooks=None,agents=None):
    webhooks=webhooks or {}
    try: execution.db.register(assistant.offline())
    except Conflict: pass
    agents=tuple(agents or ())
    tokens=[token]+[a.token for a in agents]
    if len(set(tokens))!=len(tokens) or any(len(a.token)<32 for a in agents) or len({a.scope for a in agents})!=len(agents): raise ValueError("Duplicate or weak agent credentials")
    if not isinstance(token,str) or len(token)<16: raise ValueError("Use an API token of at least 16 characters")
    rate_lock=threading.Lock()
    usage_windows={}
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(30)
        server_version="RelayGraph/0.5"
        def log_message(self,fmt,*args):
            # URLs can include user identifiers. No body, token or secrets are logged.
            sys.stderr.write(f"{self.command} {urlsplit(self.path).path.split('/')[:3]}\n")
        def send_payload(self,status,payload,content_type="application/json"):
            raw=json.dumps(payload,ensure_ascii=False,allow_nan=False).encode() if content_type=="application/json" else payload
            self.send_response(status)
            self.send_header("Content-Type",content_type)
            self.send_header("Content-Length",str(len(raw)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("X-Frame-Options","DENY")
            self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            self.end_headers()
            self.wfile.write(raw)
        def raw_body(self):
            try: size=int(self.headers.get("Content-Length","0"))
            except ValueError: raise ValueError("Invalid Content-Length")
            if size<0 or size>MAX_BODY: raise ValueError("Request exceeds maximum size")
            if self.headers.get("Content-Type","").split(";")[0]!="application/json": raise ValueError("JSON body required")
            return self.rfile.read(size)
        def body(self):
            value=json.loads(self.raw_body())
            if not isinstance(value,dict): raise ValueError("JSON object required")
            return value
        def authorized(self):
            return hmac.compare_digest(self.headers.get("Authorization","").encode(),("Bearer "+token).encode())
        def agent_access(self):
            header=self.headers.get("Authorization","").encode()
            return next((a for a in agents if hmac.compare_digest(header,("Bearer "+a.token).encode())),None)
        def agent_dispatch(self,access,path,parts,url):
            db=execution.db
            minute=int(time.monotonic()//60)
            with rate_lock:
                prior,count=usage_windows.get(access.scope,(minute,0))
                if prior!=minute: count=0
                limited=count>=access.requests_per_minute
                if not limited: usage_windows[access.scope]=(minute,count+1)
            if limited: return self.send_payload(429,{"error":"Agent request rate exceeded"})
            if parts[:2] in (["api","assistants"],["api","chats"]):
                return self.send_payload(200,assistant.dispatch(execution,access,self.command,parts,self.body() if self.command=="POST" else None))
            if path=="/api/personal-memory":
                value=personal.list_memory(db,access.scope) if self.command=="GET" else personal.write(db,access.scope,self.body())
                return self.send_payload(200,value)
            if self.command=="GET" and path=="/api/usage":
                return self.send_payload(200,{"submitted_runs":db.submission_count(access.scope),"request_limit_per_minute":access.requests_per_minute})
            if self.command=="GET" and path=="/api/capabilities":
                return self.send_payload(200,{"api_version":"1","scope":"registered-workflow-agent","idempotency":True,"personal_memory":True,"artifacts":True})
            if self.command=="GET" and path=="/api/workflows":
                return self.send_payload(200,[w for w in db.workflows() if (w["name"],w["version"]) in access.workflows])
            if self.command=="POST" and path=="/api/jobs":
                data=self.body()
                if set(data)-{"name","version","inputs"} or (data.get("name"),data.get("version")) not in access.workflows:
                    raise PermissionError("Workflow not allowed")
                w=db.workflow(data["name"],data["version"])
                key=self.headers.get("Idempotency-Key")
                if key is None: key=secrets.token_hex(24)
                return self.send_payload(200,{"id":execution.submit(w,data.get("inputs",{}),key=key,scope=access.scope)})
            if self.command=="GET" and len(parts) in (3,4) and parts[:2]==["api","jobs"]:
                if not db.owns_run(access.scope,parts[2]): raise KeyError("Run not found")
                run=db.job(parts[2])
                if (run["name"],run["version"]) not in access.workflows: raise KeyError("Run not found")
                if len(parts)==3: return self.send_payload(200,run)
                if parts[3]=="events": return self.send_payload(200,db.events(parts[2],int(parse_qs(url.query).get("after",["0"])[0])))
            return self.send_payload(403,{"error":"Agent scope does not allow this action"})
        def dispatch(self):
            url=urlsplit(self.path); path=url.path; parts=path.strip("/").split("/")
            if self.command=="GET" and path=="/openapi.json":
                return self.send_payload(200,agent_openapi())
            if self.command=="GET" and path=="/health":
                return self.send_payload(200,{"status":"ok"})
            if self.command=="GET" and path in ("/","/app.js","/assistant.js","/features.js","/style.css"):
                name="index.html" if path=="/" else path[1:]
                return self.send_payload(200,(WEB/name).read_bytes(),
                    {"features.js":"text/javascript; charset=utf-8","assistant.js":"text/javascript; charset=utf-8","index.html":"text/html; charset=utf-8","app.js":"text/javascript; charset=utf-8","style.css":"text/css; charset=utf-8"}[name])
            if self.command=="POST" and len(parts)==2 and parts[0]=="hooks":
                try:
                    job=receive(execution,webhooks,parts[1],self.headers,self.raw_body())
                except PermissionError:
                    return self.send_payload(401,{"error":"Invalid webhook signature"})
                return self.send_payload(202,{"id":job})
            if not self.authorized():
                access=self.agent_access()
                if access is not None: return self.agent_dispatch(access,path,parts,url)
                return self.send_payload(401,{"error":"Unauthorized"})
            db=execution.db
            if parts[:2] in (["api","assistants"],["api","chats"]):
                return self.send_payload(200,assistant.dispatch(execution,None,self.command,parts,self.body() if self.command=="POST" else None))
            if path=="/api/personal-memory":
                return self.send_payload(200,personal.list_memory(db,"api") if self.command=="GET" else personal.write(db,"api",self.body()))
            if self.command=="GET":
                if path=="/api/goals": value=goals.list_goals(db)
                elif len(parts)==3 and parts[:2]==["api","goals"]: value=goals.get(db,parts[2])
                elif len(parts)==4 and parts[:2]==["api","goals"] and parts[3]=="events": value=goals.events(db,parts[2],int(parse_qs(url.query).get("after",["0"])[0]))
                elif path=="/api/skills": value=skills.discover(db)
                elif path=="/api/capabilities": value={"api_version":"1","sdk":["python","javascript","typescript"],"mcp":["stdio","http-json-subset"],"registered_workflows":True,"signed_webhooks":bool(webhooks),"idempotency":True,"approval_required_for_writes":True,"goals":True,"personal_memory":True,"signed_skills":True,"artifacts":True,"isolated_sandbox_configured":execution.sandbox.enabled,"web_research_configured":bool(execution.research.hosts),"browser_configured":execution.browser.enabled}
                elif path=="/api/workflows": value=db.workflows()
                elif path=="/api/templates": value=TEMPLATES
                elif path=="/api/jobs": value=db.jobs()
                elif path=="/api/catalog":
                    value={"operations":[{**x,"enabled":x["id"] in execution.enabled} for x in execution.catalog.list()]+(
                        [{"id":"web.read","service":"Web research","category":"Research","description":"Read public HTTPS text from approved exact hosts","effect":"read",
                          "enabled":True,"configured":True,"node_kind":"web","schema":{"type":"object","properties":{"url":{"type":"string"}},"required":["url"]}}] if execution.research.hosts else []),
                           "providers":provider_catalog(execution.catalog.environ),"frameworks":[{"id":n,"effect":v[1]} for n,v in execution.frameworks.adapters.items()]}
                elif path=="/api/schedules": value=db.schedules()
                elif path=="/api/metrics": value=db.metric_counts()
                elif path=="/metrics":
                    metrics=db.metric_counts(); lines=[]
                    for k,counts in metrics.items():
                        lines.append(f"# TYPE relaygraph_{k} gauge")
                        for state,count in counts.items(): lines.append(f'relaygraph_{k}{{state="{state}"}} {count}')
                    return self.send_payload(200,("\n".join(lines)+"\n").encode(),"text/plain; version=0.0.4")
                elif len(parts)==3 and parts[:2]==["api","jobs"]: value=db.job(parts[2])
                elif len(parts)==4 and parts[:2]==["api","jobs"] and parts[3]=="events":
                    db.job(parts[2])
                    value=db.events(parts[2],int(parse_qs(url.query).get("after",["0"])[0]))
                else: return self.send_payload(404,{"error":"Not found"})
                return self.send_payload(200,value)
            if self.command=="POST":
                data=self.body()
                if path=="/mcp": return self.send_payload(200,handle_mcp(data,execution))
                if path=="/api/goals": value=goals.create(execution,data)
                elif path=="/api/goals/propose": value=goals.propose(execution,data)
                elif len(parts)==4 and parts[:2]==["api","goals"]: value=goals.command(db,parts[2],parts[3])
                elif path=="/api/skills": value=skills.install(execution,data)
                elif path=="/api/workflows/propose": value=designer.propose(execution,data)
                elif path=="/api/workflows":
                    w=Workflow.parse(data["workflow"]); execution.effects(w); value={"digest":db.register(w)}
                elif path=="/api/jobs":
                    w=Workflow.parse(data["workflow"]) if "workflow" in data else db.workflow(data["name"],data["version"])
                    value={"id":execution.submit(w,data.get("inputs",{}),key=self.headers.get("Idempotency-Key"))}
                elif len(parts)==4 and parts[:2]==["api","jobs"] and parts[3]=="approve":
                    db.decide(parts[2],data["node"],data["allow"]); value=db.job(parts[2])
                elif len(parts)==4 and parts[:2]==["api","jobs"] and parts[3]=="cancel":
                    db.cancel(parts[2]); value=db.job(parts[2])
                elif path=="/api/schedules":
                    w=db.workflow(data["name"],data["version"]); execution.effects(w)
                    value={"id":db.schedule(w,data.get("inputs",{}),data["interval"])}
                elif len(parts)==4 and parts[:2]==["api","schedules"] and parts[3]=="disable":
                    db.disable_schedule(parts[2]); value={"disabled":True}
                else: return self.send_payload(404,{"error":"Not found"})
                return self.send_payload(200,value)
            self.send_payload(405,{"error":"Method not allowed"})
        def handle_request(self):
            try: self.dispatch()
            except Conflict as e: self.send_payload(409,{"error":str(e)})
            except PermissionError: self.send_payload(403,{"error":"Operation is not enabled by policy"})
            except KeyError: self.send_payload(404,{"error":"Resource or required field not found"})
            except (ValueError,TypeError,OverflowError): self.send_payload(400,{"error":"Invalid data or workflow definition"})
            except (BrokenPipeError,ConnectionResetError): pass
            except Exception: self.send_payload(500,{"error":"Internal server error"})
        do_GET=handle_request
        do_POST=handle_request
    return ThreadingHTTPServer((host,port),Handler)

def load_execution(db):
    env=os.environ
    if os.getenv("RELAYGRAPH_VAULT_KEY"):
        from .vault import Vault,CredentialEnvironment
        env=CredentialEnvironment(os.environ,Vault(db,os.environ["RELAYGRAPH_VAULT_KEY"]))
    catalog=builtins(environ=env)
    for path in filter(None,os.environ.get("RELAYGRAPH_MANIFESTS","").split(os.pathsep)):
        catalog.load_manifest(path)
    for item in filter(None,os.environ.get("RELAYGRAPH_OPENAPI_IMPORTS","").split(os.pathsep)):
        # JSON config file: {"spec":"/path/spec.json","namespace":"myapi","base_url":"https://...","auth_env":"MY_TOKEN"}
        cfg=json.loads(Path(item).read_text()); spec=json.loads(Path(cfg.pop("spec")).read_text())
        for op in from_openapi(spec,**cfg): catalog.add(op)
    frameworks=sdk_registry(filter(None,os.environ.get("RELAYGRAPH_SDK_ADAPTERS","").split(",")))
    if os.environ.get("RELAYGRAPH_TRUST_ENTRYPOINTS")=="1":
        catalog.load_entrypoints(); frameworks.load_entrypoints()
    return Execution(db,catalog,frameworks)

def main(argv=None):
    p=argparse.ArgumentParser(prog="relaygraph-platform")
    p.add_argument("--db",default="relaygraph-platform.sqlite")
    sub=p.add_subparsers(dest="command",required=True)
    serve=sub.add_parser("serve"); serve.add_argument("--host",default="127.0.0.1"); serve.add_argument("--port",type=int,default=8765)
    serve.add_argument("--workers",type=int,default=2); serve.add_argument("--allow-remote",action="store_true")
    worker=sub.add_parser("worker"); worker.add_argument("--concurrency",type=int,default=2)
    args=p.parse_args(argv)
    execution=load_execution(Database(args.db))
    async def workers(count,stop=None):
        if not 1<=count<=32: raise ValueError("Worker concurrency range: 1-32")
        await asyncio.gather(*(Worker(execution).run(stop) for _ in range(count)))
    if args.command=="worker":
        try: asyncio.run(workers(args.concurrency))
        except KeyboardInterrupt: pass
        return
    token=os.environ.get("RELAYGRAPH_API_TOKEN")
    if args.host not in ("127.0.0.1","localhost","::1") and (not args.allow_remote or not token):
        p.error("Remote bind requires explicit --allow-remote and configured API token; put behind TLS")
    if not token: token=secrets.token_urlsafe(32); print(f"Local Studio access token: {token}",flush=True)
    stop=threading.Event(); threads=[]
    if not 0<=args.workers<=32: p.error("Worker count range: 0-32")
    if args.workers:
        thread=threading.Thread(target=lambda:asyncio.run(workers(args.workers,stop)),daemon=True); thread.start(); threads.append(thread)
    hooks=load_webhooks(json.loads(os.environ.get("RELAYGRAPH_WEBHOOKS","{}")),os.environ)
    agents=load_agents(json.loads(os.environ.get("RELAYGRAPH_AGENT_ACCESS","{}")),os.environ)
    server=create_server(execution,token,args.host,args.port,webhooks=hooks,agents=agents)
    print(f"RelayGraph Studio: http://{args.host}:{server.server_port}",flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally:
        stop.set(); server.server_close()
        for t in threads: t.join(timeout=5)
if __name__=="__main__": main()
