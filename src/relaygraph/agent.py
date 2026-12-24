"""Bounded model/tool loops, explicit allowlists, and an OpenAI-compatible adapter."""
from __future__ import annotations
import asyncio
import json
import os
import urllib.request
from dataclasses import dataclass, field
from typing import Protocol, Callable
from .store import clone, encode

@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict

@dataclass(frozen=True)
class Reply:
    text: str = ""
    calls: tuple[ToolCall, ...] = ()
    usage: dict = field(default_factory=dict)

class Model(Protocol):
    async def complete(self, messages: list[dict], tools: list[dict]) -> Reply: ...

@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict
    fn: Callable
    timeout: float = 30
    def __post_init__(self):
        if not self.name or self.timeout <= 0 or self.parameters.get("type") != "object":
            raise ValueError("Tool requires a name, timeout and object parameter schema")
    def definition(self):
        return {"type":"function","function":{"name":self.name,"description":self.description,
                                               "parameters":clone(self.parameters)}}

def validate(schema, value, path="$"):
    """A deliberately small JSON Schema subset; reject unsupported keywords."""
    supported = {"type","properties","required","additionalProperties","items","enum","description",
                 "title","default"}
    unknown = set(schema) - supported
    if unknown:
        raise ValueError(f"Unsupported schema keywords: {sorted(unknown)}")
    kind = schema.get("type")
    checks = {"object":lambda x:isinstance(x,dict),"array":lambda x:isinstance(x,list),
              "string":lambda x:isinstance(x,str),"integer":lambda x:type(x) is int,
              "number":lambda x:type(x) in (int,float),"boolean":lambda x:type(x) is bool,
              "null":lambda x:x is None}
    if kind is not None and (kind not in checks or not checks[kind](value)):
        raise ValueError(f"{path}: expected {kind}")
    if "enum" in schema and value not in schema["enum"]:
        raise ValueError(f"{path}: invalid enum")
    if isinstance(value,dict):
        props = schema.get("properties",{})
        missing = set(schema.get("required",[])) - value.keys()
        if missing:
            raise ValueError(f"{path}: missing {sorted(missing)}")
        extra = set(value) - props.keys()
        if schema.get("additionalProperties") is False and extra:
            raise ValueError(f"{path}: unexpected {sorted(extra)}")
        for key in value:
            if key in props:
                validate(props[key],value[key],f"{path}.{key}")
            elif isinstance(schema.get("additionalProperties"),dict):
                validate(schema["additionalProperties"],value[key],f"{path}.{key}")
    if isinstance(value,list) and "items" in schema:
        for i,x in enumerate(value):
            validate(schema["items"],x,f"{path}[{i}]")

class ToolRegistry:
    def __init__(self,*tools:Tool):
        self.tools={t.name:t for t in tools}
        if len(self.tools) != len(tools):
            raise ValueError("Duplicate tool names")
    def definitions(self, allowed):
        if set(allowed)-self.tools.keys():
            raise ValueError("Unknown allowed tool")
        return [self.tools[n].definition() for n in sorted(set(allowed))]
    async def invoke(self, call: ToolCall, allowed: frozenset[str]):
        if call.name not in allowed or call.name not in self.tools:
            raise PermissionError(f"Tool not allowed: {call.name}")
        tool = self.tools[call.name]
        validate(tool.parameters,call.arguments)
        result = await asyncio.wait_for(tool.fn(**clone(call.arguments)),tool.timeout)
        return clone(result)

class Agent:
    def __init__(self, model: Model, registry: ToolRegistry | None=None, *,
                 system: str="You are a helpful assistant.", allowed=(),
                 max_turns=8,max_calls=16,max_tokens=50000, timeout=120):
        if min(max_turns,max_calls,max_tokens,timeout)<=0:
            raise ValueError("Budgets must be positive")
        self.model,self.registry = model,registry or ToolRegistry()
        self.system,self.allowed=system,frozenset(allowed)
        self.max_turns,self.max_calls,self.max_tokens,self.timeout=max_turns,max_calls,max_tokens,timeout
        self.definitions=self.registry.definitions(self.allowed)
    async def run(self, prompt: str):
        async with asyncio.timeout(self.timeout):
            return await self._run(prompt)
    async def _run(self,prompt):
        messages=[{"role":"system","content":self.system},{"role":"user","content":prompt}]
        total_calls=0
        usage={}
        seen=set()
        for turn in range(1,self.max_turns+1):
            reply=await self.model.complete(clone(messages),clone(self.definitions))
            for k,v in reply.usage.items():
                if type(v) is int and v>=0:
                    usage[k]=usage.get(k,0)+v
            tokens=usage.get("total_tokens",usage.get("prompt_tokens",0)+usage.get("completion_tokens",0))
            if tokens>self.max_tokens:
                raise RuntimeError("Reported token budget exceeded")
            if not reply.calls:
                return {"text":reply.text,"turns":turn,"tool_calls":total_calls,"usage":usage}
            if total_calls+len(reply.calls)>self.max_calls:
                raise RuntimeError("Tool call budget exceeded")
            ids=[c.id for c in reply.calls]
            if not all(ids) or len(set(ids))!=len(ids) or seen.intersection(ids):
                raise RuntimeError("Duplicate or empty tool call ID")
            seen.update(ids)
            messages.append({"role":"assistant","content":reply.text or None,"tool_calls":[
                {"id":c.id,"type":"function","function":{"name":c.name,"arguments":encode(c.arguments)}}
                for c in reply.calls]})
            for call in reply.calls:
                total_calls+=1
                try:
                    result={"ok":True,"value":await self.registry.invoke(call,self.allowed)}
                except (PermissionError,ValueError,TypeError,TimeoutError) as exc:
                    result={"ok":False,"error":f"{type(exc).__name__}: {exc}"}
                messages.append({"role":"tool","tool_call_id":call.id,"content":encode(result)})
        raise RuntimeError("Model turn budget exceeded")

class OpenAICompatible:
    """Chat-completions adapter; supply the endpoint and credentials you trust."""
    def __init__(self, model: str, base_url="https://api.openai.com/v1",api_key=None, timeout=60,
                 max_completion_tokens=1024):
        self.model,self.url=model,base_url.rstrip("/")+"/chat/completions"
        self.api_key=api_key if api_key is not None else os.environ.get("OPENAI_API_KEY","")
        self.timeout,self.max_completion_tokens=timeout,max_completion_tokens
    async def complete(self,messages,tools):
        body={"model":self.model,"messages":messages,"max_completion_tokens":self.max_completion_tokens}
        if tools:
            body["tools"]=tools
        def request():
            headers={"Content-Type":"application/json"}
            if self.api_key:
                headers["Authorization"]="Bearer "+self.api_key
            req=urllib.request.Request(self.url,data=encode(body).encode(),headers=headers,method="POST")
            with urllib.request.urlopen(req,timeout=self.timeout) as response:
                return json.load(response)
        response=await asyncio.to_thread(request)
        message=response["choices"][0]["message"]
        calls=tuple(ToolCall(c["id"],c["function"]["name"],
                             json.loads(c["function"]["arguments"])) for c in message.get("tool_calls") or [])
        return Reply(message.get("content") or "",calls,response.get("usage") or {})
