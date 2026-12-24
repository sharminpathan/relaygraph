"""Model adapters with explicit protocol translations and configurable fallback."""
from __future__ import annotations
import asyncio
import json
import os
from dataclasses import dataclass
from ..agent import Reply, ToolCall
from .catalog import HTTP, ConnectorError, checked_base
from ..store import encode

@dataclass(frozen=True)
class Provider:
    name:str
    protocol:str
    base:str
    key_env:str
    base_env:str=""
    allow_local:bool=False

PROVIDERS = {
    "openai":Provider("OpenAI","openai","https://api.openai.com/v1","OPENAI_API_KEY"),
    "azure":Provider("Azure OpenAI","openai","","AZURE_OPENAI_API_KEY","AZURE_OPENAI_BASE_URL"),
    "anthropic":Provider("Anthropic","anthropic","https://api.anthropic.com/v1","ANTHROPIC_API_KEY"),
    "gemini":Provider("Gemini","gemini","https://generativelanguage.googleapis.com/v1beta","GEMINI_API_KEY"),
    "ollama":Provider("Ollama","openai","http://localhost:11434/v1","","OLLAMA_BASE_URL",True),
    "vllm":Provider("vLLM","openai","http://localhost:8000/v1","VLLM_API_KEY","VLLM_BASE_URL",True),
    "groq":Provider("Groq","openai","https://api.groq.com/openai/v1","GROQ_API_KEY"),
    "openrouter":Provider("OpenRouter","openai","https://openrouter.ai/api/v1","OPENROUTER_API_KEY"),
    "together":Provider("Together","openai","https://api.together.xyz/v1","TOGETHER_API_KEY"),
    "mistral":Provider("Mistral","openai","https://api.mistral.ai/v1","MISTRAL_API_KEY"),
    "deepseek":Provider("DeepSeek","openai","https://api.deepseek.com/v1","DEEPSEEK_API_KEY"),
    "fireworks":Provider("Fireworks","openai","https://api.fireworks.ai/inference/v1","FIREWORKS_API_KEY"),
    "bedrock":Provider("AWS Bedrock","bedrock","","AWS_DEFAULT_REGION"),
}

def parse_openai(response):
    msg=response["choices"][0]["message"]
    return Reply(msg.get("content") or "",tuple(ToolCall(c["id"],c["function"]["name"],json.loads(c["function"]["arguments"]))
                                                for c in msg.get("tool_calls") or []),response.get("usage") or {})

def anthropic_request(messages,tools):
    system=[]; converted=[]
    for m in messages:
        role=m["role"]
        if role=="system": system.append(m["content"]); continue
        if role=="tool":
            part={"type":"tool_result","tool_use_id":m["tool_call_id"],"content":m["content"]}
            if converted and converted[-1]["role"]=="user" and isinstance(converted[-1]["content"],list):
                converted[-1]["content"].append(part)
            else: converted.append({"role":"user","content":[part]})
        elif role=="assistant":
            content=[]
            if m.get("content"): content.append({"type":"text","text":m["content"]})
            for call in m.get("tool_calls",[]):
                fn=call["function"]
                content.append({"type":"tool_use","id":call["id"],"name":fn["name"],"input":json.loads(fn["arguments"])})
            converted.append({"role":"assistant","content":content})
        else: converted.append({"role":"user","content":m["content"]})
    return {"system":"\n".join(system),"messages":converted,**({"tools":[
        {"name":t["function"]["name"],"description":t["function"]["description"],"input_schema":t["function"]["parameters"]}
        for t in tools]} if tools else {})}

def parse_anthropic(reply):
    blocks=reply.get("content",[])
    u=reply.get("usage",{}); i=u.get("input_tokens",0); o=u.get("output_tokens",0)
    return Reply("".join(b["text"] for b in blocks if b["type"]=="text"),
                 tuple(ToolCall(b["id"],b["name"],b["input"]) for b in blocks if b["type"]=="tool_use"),
                 {"prompt_tokens":i,"completion_tokens":o,"total_tokens":i+o})

def gemini_request(messages,tools):
    system=[]; contents=[]; names={}
    for m in messages:
        role=m["role"]
        if role=="system": system.append(m["content"]); continue
        if role=="tool":
            value=json.loads(m["content"])
            part={"functionResponse":{"name":names[m["tool_call_id"]],"response":value}}
            if contents and contents[-1]["role"]=="user" and "functionResponse" in contents[-1]["parts"][-1]:
                contents[-1]["parts"].append(part)
            else: contents.append({"role":"user","parts":[part]})
        elif role=="assistant":
            parts=[{"text":m["content"]}] if m.get("content") else []
            for call in m.get("tool_calls",[]):
                fn=call["function"]; names[call["id"]]=fn["name"]
                parts.append({"functionCall":{"name":fn["name"],"args":json.loads(fn["arguments"])}})
            contents.append({"role":"model","parts":parts})
        else: contents.append({"role":"user","parts":[{"text":m["content"]}]})
    result={"contents":contents}
    if system: result["systemInstruction"]={"parts":[{"text":"\n".join(system)}]}
    if tools: result["tools"]=[{"functionDeclarations":[
        {"name":t["function"]["name"],"description":t["function"]["description"],"parameters":t["function"]["parameters"]}
        for t in tools]}]
    return result

def parse_gemini(reply):
    import uuid
    candidates=reply.get("candidates",[])
    if not candidates: raise ConnectorError("Gemini returned no candidate")
    parts=candidates[0].get("content",{}).get("parts",[])
    usage=reply.get("usageMetadata",{})
    return Reply("".join(p.get("text","") for p in parts if not p.get("thought")),
                 tuple(ToolCall(p["functionCall"].get("id") or uuid.uuid4().hex,p["functionCall"]["name"],
                                p["functionCall"].get("args",{})) for p in parts if "functionCall" in p),
                 {"prompt_tokens":usage.get("promptTokenCount",0),"completion_tokens":usage.get("candidatesTokenCount",0),
                  "total_tokens":usage.get("totalTokenCount",0)})

class ProviderModel:
    def __init__(self,provider,model,*,max_output=1024,transport=None,environ=None):
        if provider not in PROVIDERS or not isinstance(model,str) or not model: raise ValueError("Unknown provider or model")
        if type(max_output) is not int or not 1<=max_output<=65536: raise ValueError("Invalid output token limit")
        self.provider,self.model=provider,model
        self.max_output=max_output; self.spec=PROVIDERS[provider]; self.http=transport or HTTP()
        self.env=os.environ if environ is None else environ
    async def complete(self,messages,tools):
        s=self.spec
        if s.protocol=="bedrock": return await self._bedrock(messages,tools)
        base=checked_base(self.env.get(s.base_env,s.base) if s.base_env else s.base,s.allow_local)
        key=self.env.get(s.key_env,"") if s.key_env else ""
        if s.key_env and not key and not s.allow_local: raise ConnectorError(f"Configure {s.key_env}")
        if s.protocol=="openai":
            body={"model":self.model,"messages":messages,
                  ("max_completion_tokens" if self.provider in ("openai","azure") else "max_tokens"):self.max_output}
            if tools: body["tools"]=tools
            headers={"Authorization":"Bearer "+key} if key else {}
            if self.provider=="azure": headers={"api-key":key}
            reply=await self.http.request("POST",base+"/chat/completions",headers,body)
            return parse_openai(reply)
        if s.protocol=="anthropic":
            body={"model":self.model,"max_tokens":self.max_output,**anthropic_request(messages,tools)}
            return parse_anthropic(await self.http.request("POST",base+"/messages",
                 {"x-api-key":key,"anthropic-version":"2023-06-01"},body))
        from urllib.parse import quote
        body=gemini_request(messages,tools)
        body["generationConfig"]={"maxOutputTokens":self.max_output}
        return parse_gemini(await self.http.request("POST",base+"/models/"+quote(self.model,safe="")+":generateContent",
                            {"x-goog-api-key":key},body))
    async def _bedrock(self,messages,tools):
        def invoke():
            try: import boto3
            except ImportError: raise ConnectorError("Install relaygraph[aws]") from None
            system=[]; converted=[]
            for m in messages:
                role=m["role"]
                if role=="system": system.append({"text":m["content"]}); continue
                if role=="tool":
                    value=json.loads(m["content"])
                    content={"toolResult":{"toolUseId":m["tool_call_id"],"content":[{"json":value}],
                                           "status":"success" if value.get("ok",True) else "error"}}
                    if converted and converted[-1]["role"]=="user" and "toolResult" in converted[-1]["content"][-1]:
                        converted[-1]["content"].append(content)
                    else: converted.append({"role":"user","content":[content]})
                    continue
                content=[{"text":m["content"]}] if m.get("content") else []
                for c in m.get("tool_calls",[]):
                    content.append({"toolUse":{"toolUseId":c["id"],"name":c["function"]["name"],
                                               "input":json.loads(c["function"]["arguments"])}})
                converted.append({"role":role,"content":content})
            args={"modelId":self.model,"messages":converted,"inferenceConfig":{"maxTokens":self.max_output}}
            if system: args["system"]=system
            if tools: args["toolConfig"]={"tools":[{"toolSpec":{"name":t["function"]["name"],"description":t["function"]["description"],
                                                  "inputSchema":{"json":t["function"]["parameters"]}}} for t in tools]}
            result=boto3.client("bedrock-runtime",region_name=self.env.get("AWS_DEFAULT_REGION")).converse(**args)
            parts=result["output"]["message"]["content"]; u=result.get("usage",{})
            return Reply("".join(p.get("text","") for p in parts),tuple(ToolCall(p["toolUse"]["toolUseId"],
                        p["toolUse"]["name"],p["toolUse"]["input"]) for p in parts if "toolUse" in p),
                        {"prompt_tokens":u.get("inputTokens",0),"completion_tokens":u.get("outputTokens",0),"total_tokens":u.get("totalTokens",0)})
        return await asyncio.to_thread(invoke)

class RoutingModel:
    """Ordered cost/latency policy is operator supplied; only retry transient failures."""
    def __init__(self,models,on_route=None):
        if not models: raise ValueError("At least one model required")
        self.models=models
        self.on_route=on_route
    async def complete(self,messages,tools):
        for i,model in enumerate(self.models):
            try:
                result=await model.complete(messages,tools)
                if self.on_route: self.on_route(i,"success")
                return result
            except ConnectorError as err:
                if self.on_route: self.on_route(i,"failed")
                if not err.retryable or i==len(self.models)-1: raise
        raise RuntimeError("No provider available")

async def embedding(provider,model,text,*,transport=None,environ=None):
    spec=PROVIDERS[provider]
    if spec.protocol!="openai": raise ValueError("Embedding adapter currently requires OpenAI-compatible endpoint")
    env=os.environ if environ is None else environ
    base=checked_base(env.get(spec.base_env,spec.base) if spec.base_env else spec.base,spec.allow_local)
    key=env.get(spec.key_env,"") if spec.key_env else ""
    if spec.key_env and not key and not spec.allow_local: raise ConnectorError(f"Configure {spec.key_env}")
    headers={"api-key":key} if provider=="azure" else {"Authorization":"Bearer "+key} if key else {}
    result=await (transport or HTTP()).request("POST",base+"/embeddings",headers,{"model":model,"input":text})
    return result["data"][0]["embedding"]

def provider_catalog(environ=None):
    env=os.environ if environ is None else environ
    return [{"id":key,"name":p.name,"protocol":p.protocol,"credential_env":p.key_env,"base_env":p.base_env,
             "configured":bool(env.get(p.key_env)) if p.key_env else True} for key,p in PROVIDERS.items()]
