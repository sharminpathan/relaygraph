import unittest
import json
import sys
from pathlib import Path
from relaygraph import *
from relaygraph.mcp import MCPClient

class Scripted:
    def __init__(self,*responses):
        self.responses=iter(responses)
        self.messages=[]
    async def complete(self,messages,tools):
        self.messages.append(messages)
        return next(self.responses)

async def add(a,b): return a+b
ADD=Tool("add","Add integers",{"type":"object","properties":{"a":{"type":"integer"},"b":{"type":"integer"}},
                              "required":["a","b"],"additionalProperties":False},add)

class Agents(unittest.IsolatedAsyncioTestCase):
    async def test_tool_loop(self):
        model=Scripted(Reply(calls=(ToolCall("1","add",{"a":2,"b":3}),),usage={"total_tokens":20}),
                       Reply("5",usage={"total_tokens":10}))
        result=await Agent(model,ToolRegistry(ADD),allowed=["add"]).run("2+3")
        self.assertEqual(result,{"text":"5","turns":2,"tool_calls":1,"usage":{"total_tokens":30}})
        self.assertEqual(json.loads(model.messages[-1][-1]["content"])["value"],5)
    async def test_allowlist(self):
        model=Scripted(Reply(calls=(ToolCall("1","add",{"a":2,"b":3}),)),Reply("denied"))
        await Agent(model,ToolRegistry(ADD)).run("2+3")
        self.assertFalse(json.loads(model.messages[-1][-1]["content"])["ok"])
    async def test_bad_arguments(self):
        reg=ToolRegistry(ADD)
        for bad in [{"a":True,"b":4},{"a":4},{"a":4,"b":5,"c":6}]:
            with self.assertRaises(ValueError):
                await reg.invoke(ToolCall("1","add",bad),frozenset(["add"]))
    async def test_budget(self):
        model=Scripted(Reply(calls=(ToolCall("1","add",{"a":1,"b":2}),)*2))
        with self.assertRaisesRegex(RuntimeError,"budget"):
            await Agent(model,ToolRegistry(ADD),allowed=["add"],max_calls=1).run("x")
    async def test_duplicate_id(self):
        call=ToolCall("same","add",{"a":1,"b":2})
        model=Scripted(Reply(calls=(call,)),Reply(calls=(call,)))
        with self.assertRaisesRegex(RuntimeError,"Duplicate"):
            await Agent(model,ToolRegistry(ADD),allowed=["add"]).run("x")
    async def test_token_budget(self):
        model=Scripted(Reply("x",usage={"total_tokens":100}))
        with self.assertRaisesRegex(RuntimeError,"token"):
            await Agent(model,max_tokens=50).run("x")
    async def test_evaluation(self):
        async def run(x): return x*2
        report=await evaluate(run,[Case("pass",2,lambda x:x==4),Case("fail",3,lambda x:x==5)])
        self.assertEqual(report["pass_rate"],.5)
    async def test_mcp(self):
        path=Path(__file__).with_name("fake_mcp.py")
        async with MCPClient([sys.executable,str(path)]) as client:
            tools=await client.tools()
            self.assertEqual(len(tools),2)
            tools=ToolRegistry(*tools)
            result=await tools.invoke(ToolCall("1","echo",{"value":"hello"}),frozenset(["echo"]))
            self.assertEqual(result["content"][0]["text"],"hello")
    async def test_openai_wire_format(self):
        from unittest.mock import patch
        import io
        response={"choices":[{"message":{"content":None,"tool_calls":[
            {"id":"x","function":{"name":"add","arguments":"{\"a\":1,\"b\":2}"}}]}}],
                  "usage":{"total_tokens":9}}
        with patch("urllib.request.urlopen",return_value=io.BytesIO(json.dumps(response).encode())) as mock:
            adapter=OpenAICompatible("fixture",base_url="https://example.invalid/v1",api_key="test")
            result=await adapter.complete([{"role":"user","content":"1+2"}],[ADD.definition()])
            req=mock.call_args.args[0]
            self.assertEqual(req.full_url,"https://example.invalid/v1/chat/completions")
            self.assertEqual(json.loads(req.data)["tools"][0]["function"]["name"],"add")
            self.assertEqual(result.calls[0].arguments,{"a":1,"b":2})
