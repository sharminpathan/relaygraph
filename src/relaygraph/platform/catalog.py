"""Declarative connector SDK. Credentials/configuration are operator supplied only."""
from __future__ import annotations
import asyncio
import base64
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from importlib.metadata import entry_points
from pathlib import Path
from typing import Callable
from ..store import clone, encode

class ConnectorError(RuntimeError):
    def __init__(self,message,retryable=False,uncertain=False):
        super().__init__(message)
        self.retryable,self.uncertain=retryable,uncertain

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*_args,**_kwargs):
        return None

class HTTP:
    """No redirects, no system proxy, bounded JSON response, no secrets in errors."""
    def __init__(self,max_bytes=2_000_000, timeout=30):
        self.max_bytes,self.timeout=max_bytes,timeout
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    async def request(self,method,url,headers=None,body=None):
        def send():
            req=urllib.request.Request(url,data=encode(body).encode() if body is not None else None,
                 headers={"Accept":"application/json",**({"Content-Type":"application/json"} if body is not None else {}),**(headers or {})},method=method)
            try:
                with self.opener.open(req,timeout=self.timeout) as res:
                    raw=res.read(self.max_bytes+1)
                    if len(raw)>self.max_bytes: raise ConnectorError("Response too large",uncertain=True)
                    if not raw: return None
                    try: return json.loads(raw)
                    except (ValueError,UnicodeError): raise ConnectorError("Expected JSON response",uncertain=True) from None
            except urllib.error.HTTPError as exc:
                code=exc.code
                raise ConnectorError(f"Remote HTTP {code}",retryable=code in (408,425,429,500,502,503,504),
                                     uncertain=code in (408,425,500,502,503,504)) from None
            except (urllib.error.URLError,TimeoutError,OSError):
                raise ConnectorError("Remote connection failed",retryable=True,uncertain=True) from None
        return await asyncio.to_thread(send)

PLACEHOLDER=re.compile(r"\{([A-Za-z_][A-Za-z0-9_-]*)\}")
SAFE_NAME=re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
def checked_base(url,allow_local=False):
    parsed=urllib.parse.urlsplit(url)
    if not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Invalid connector base URL")
    if parsed.scheme!="https" and not (allow_local and parsed.scheme=="http" and parsed.hostname in {"localhost","127.0.0.1","::1"}):
        raise ValueError("HTTPS required; loopback HTTP is operator opt-in")
    return url.rstrip("/")

@dataclass(frozen=True)
class Operation:
    id:str
    service:str
    category:str
    description:str
    method:str
    path:str
    base:str
    auth_env:str=""
    auth_kind:str="bearer"
    base_env:str=""
    required:tuple[str,...]=()
    query:tuple[str,...]=()
    headers:dict=field(default_factory=dict)
    effect:str="read"
    body:bool=False
    source:str=""
    idempotency_header:str=""
    allow_local:bool=False
    def __post_init__(self):
        if not SAFE_NAME.fullmatch(self.id) or self.method not in {"GET","POST","PATCH","PUT","DELETE"}:
            raise ValueError("Invalid operation")
        if not self.path.startswith("/") or self.path.startswith("//") or "?" in self.path or "#" in self.path:
            raise ValueError("Operation path must be relative to configured base")
        if self.auth_kind not in {"bearer","basic","header","none","raw"}: raise ValueError("Unsupported auth")
        if self.effect not in {"read","write"}: raise ValueError("Invalid effect")
        if self.method in {"POST","PATCH","PUT","DELETE"} and self.effect=="read" and self.method!="POST":
            raise ValueError("Mutating methods must declare write effect")
        if self.base: checked_base(self.base,self.allow_local)
    def arguments(self):
        return sorted(set(PLACEHOLDER.findall(self.path))|set(self.required)|set(self.query)|({"body"} if self.body else set()))
    def schema(self):
        required=sorted(set(PLACEHOLDER.findall(self.path))|set(self.required)|({"body"} if self.body else set()))
        properties={k:{"type":"object"} if k=="body" else {} for k in self.arguments()}
        return {"type":"object","properties":properties,"required":required,"additionalProperties":False}

class Catalog:
    def __init__(self,operations=(),transport=None,environ=None):
        self.operations={}
        self.transport=transport or HTTP()
        self.environ=os.environ if environ is None else environ
        for operation in operations: self.add(operation)
    def add(self,operation):
        if operation.id in self.operations: raise ValueError("Duplicate connector operation")
        self.operations[operation.id]=operation
    def get(self,ident):
        if ident not in self.operations: raise KeyError("Unknown connector operation")
        return self.operations[ident]
    def list(self):
        result=[]
        for o in sorted(self.operations.values(),key=lambda x:x.id):
            configured=(not o.auth_env or bool(self.environ.get(o.auth_env))) and (bool(o.base) or bool(self.environ.get(o.base_env)))
            result.append({"id":o.id,"service":o.service,"category":o.category,"description":o.description,"effect":o.effect,
                           "configured":configured,"arguments":o.arguments(),"schema":o.schema(),
                           "credential_env":o.auth_env,"base_env":o.base_env,"source":o.source})
        return result
    def load_entrypoints(self):
        """Explicit operator action; Python plugins are trusted executable code."""
        for ep in entry_points(group="relaygraph.connectors"):
            for op in ep.load()(): self.add(op)
    def load_manifest(self,path):
        obj=json.loads(Path(path).read_text())
        if not isinstance(obj,list): raise ValueError("Connector manifest must be a list")
        for value in obj:
            self.add(Operation(**{**value,"required":tuple(value.get("required",[])),"query":tuple(value.get("query",[]))}))
    async def call(self,ident,args,operation_id=None,allow_write=False):
        o=self.get(ident)
        if o.effect=="write" and not allow_write: raise PermissionError("Write operation requires explicit approval")
        if not isinstance(args,dict): raise ValueError("Connector arguments must be an object")
        required=set(PLACEHOLDER.findall(o.path))|set(o.required)|({"body"} if o.body else set())
        if required-args.keys() or set(args)-set(o.arguments()):
            raise ValueError("Missing or unexpected connector arguments")
        if o.body and not isinstance(args["body"],dict): raise ValueError("JSON body must be an object")
        base=checked_base(self.environ.get(o.base_env,o.base) if o.base_env else o.base,o.allow_local)
        def segment(m):
            value=args[m.group(1)]
            if isinstance(value,(str,int)) and str(value) not in {".","..",""}:
                return urllib.parse.quote(str(value),safe="")
            raise ValueError("Invalid path argument")
        path=PLACEHOLDER.sub(segment,o.path)
        query={k:args[k] for k in o.query if k in args}
        if any(not isinstance(v,(str,int,float,bool,list)) or isinstance(v,list) and any(not isinstance(x,(str,int,float,bool)) for x in v) for v in query.values()):
            raise ValueError("Invalid query parameter")
        url=base+path+("?" + urllib.parse.urlencode(query,doseq=True) if query else "")
        headers=clone(o.headers)
        if o.auth_env:
            credential=self.environ.get(o.auth_env)
            if not credential: raise ConnectorError(f"Operator must configure {o.auth_env}")
            if o.auth_kind=="bearer": headers["Authorization"]="Bearer "+credential
            elif o.auth_kind=="basic": headers["Authorization"]="Basic "+base64.b64encode(credential.encode()).decode()
            elif o.auth_kind=="header": headers["api-key" if o.service=="Qdrant" else "X-API-Key"]=credential
            elif o.auth_kind=="raw": headers["Authorization"]=credential
        if o.idempotency_header and operation_id: headers[o.idempotency_header]=operation_id
        response=await self.transport.request(o.method,url,headers,args.get("body") if o.body else None)
        # Some APIs return error envelopes with 2xx HTTP status.
        if o.service=="Slack" and isinstance(response,dict) and response.get("ok") is False:
            raise ConnectorError("Slack rejected operation")
        if o.service=="Telegram" and isinstance(response,dict) and response.get("ok") is False:
            raise ConnectorError("Telegram rejected operation")
        return clone(response)

def from_openapi(spec,*,namespace,base_url,auth_env="",auth_kind="bearer",allow_local=False,service="Custom API"):
    """Import JSON OpenAPI HTTP JSON operations. Operator chooses base and auth.
    References, operation-specific servers/auth, multipart, and non-JSON bodies are rejected.
    POST/PATCH/PUT/DELETE require approval even when actually read-only.
    """
    checked_base(base_url,allow_local)
    if not isinstance(spec.get("paths"),dict): raise ValueError("OpenAPI paths required")
    operations=[]
    for path,item in spec["paths"].items():
        if "$ref" in item: raise ValueError("Resolve path refs before import")
        for method,operation in item.items():
            if method.upper() not in {"GET","POST","PATCH","PUT","DELETE"}: continue
            if not isinstance(operation,dict) or "$ref" in operation or "servers" in operation:
                raise ValueError("Unsupported OpenAPI operation")
            query=[]; required=[]
            combined={}
            for p in item.get("parameters",[])+operation.get("parameters",[]):
                if "$ref" in p or p.get("in") not in ("query","path"):
                    raise ValueError("Resolve refs and use path/query parameters only")
                combined[(p["in"],p["name"])]=p
            for (location,name),p in combined.items():
                if location=="query": query.append(name)
                if p.get("required") or location=="path": required.append(name)
            body="requestBody" in operation
            if body and "application/json" not in operation["requestBody"].get("content",{}):
                raise ValueError("Only JSON request bodies supported")
            slug=operation.get("operationId") or re.sub(r"[^a-zA-Z0-9]+","_",method+"_"+path).strip("_")
            operations.append(Operation(namespace+"."+slug,service,"Custom",operation.get("summary",slug),
                              method.upper(),path,base_url,auth_env,auth_kind,required=tuple(required),
                              query=tuple(query),effect="read" if method=="get" else "write",
                              body=body,allow_local=allow_local))
    return operations

def builtins(transport=None,environ=None):
    from .builtin_connectors import operations
    return Catalog(operations(),transport,environ)
