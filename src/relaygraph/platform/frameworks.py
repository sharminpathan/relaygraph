"""Bring-your-own-agent adapters. Import trusted Python plugins at worker startup."""
from __future__ import annotations
import asyncio
import dataclasses
import inspect
from importlib.metadata import entry_points
from ..store import clone

def json_result(value):
    if hasattr(value,"model_dump"): value=value.model_dump(mode="json")
    elif dataclasses.is_dataclass(value): value=dataclasses.asdict(value)
    return clone(value)

class FrameworkRegistry:
    def __init__(self):
        self.adapters={}
    def register(self,name,fn,effect="write"):
        if name in self.adapters or effect not in ("read","write"): raise ValueError("Invalid framework registration")
        self.adapters[name]=(fn,effect)
    def load_entrypoints(self):
        for ep in entry_points(group="relaygraph.frameworks"):
            for name,fn,effect in ep.load()(): self.register(name,fn,effect)
    async def invoke(self,name,inputs):
        fn,_=self.adapters[name]
        value=fn(inputs) if inspect.iscoroutinefunction(fn) else await asyncio.to_thread(fn,inputs)
        if inspect.isawaitable(value): value=await value
        return json_result(value)

def langgraph(graph):
    async def call(inputs): return await graph.ainvoke(inputs)
    return call

def crewai(crew):
    async def call(inputs):
        if hasattr(crew,"kickoff_async"): result=await crew.kickoff_async(inputs=inputs)
        else: result=await asyncio.to_thread(crew.kickoff,inputs=inputs)
        if getattr(result,"json_dict",None) is not None: return result.json_dict
        return {"text":str(result)}
    return call

def openai_agents(agent,runner=None):
    async def call(inputs):
        r=runner
        if r is None:
            from agents import Runner
            r=Runner
        result=await r.run(agent,inputs["prompt"])
        return {"output":json_result(result.final_output)}
    return call

def autogen(team):
    async def call(inputs):
        result=await team.run(task=inputs["prompt"])
        return {"messages":[json_result(x) for x in result.messages],"stop_reason":result.stop_reason}
    return call

def google_adk(runner,content_factory=None):
    async def call(inputs):
        if content_factory is None:
            from google.genai.types import Content, Part
            content=Content(role="user",parts=[Part(text=inputs["prompt"])])
        else: content=content_factory(inputs["prompt"])
        events=[]
        async for event in runner.run_async(user_id=inputs["user_id"],session_id=inputs["session_id"],new_message=content):
            events.append(json_result(event))
        return {"events":events}
    return call

def callable_agent(fn):
    return fn

def mcp_tool(client,tool_name):
    async def call(inputs):
        if hasattr(client,"call"):
            return await client.call(tool_name,inputs)
        return await client.request("tools/call",{"name":tool_name,"arguments":inputs})
    return call

def a2a_agent(client):
    async def call(inputs): return await client.send(inputs["prompt"])
    return call
