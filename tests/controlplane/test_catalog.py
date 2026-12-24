import unittest
import json
from relaygraph.platform.catalog import *
from relaygraph.platform.providers import ProviderModel,RoutingModel,PROVIDERS
from relaygraph.platform.protocols import MCPHTTP,A2AClient,MCP_VERSION
from relaygraph.platform.frameworks import *
from relaygraph.agent import Reply

class Transport:
    def __init__(self,result=None): self.calls=[];self.result=result
    async def request(self,method,url,headers,body):
        self.calls.append((method,url,headers,body))
        if isinstance(self.result,Exception): raise self.result
        if callable(self.result): return self.result(method,url,headers,body)
        return self.result

class CatalogContracts(unittest.IsolatedAsyncioTestCase):
    async def test_all_builtin_wire_contracts(self):
        from relaygraph.platform.builtin_connectors import operations
        ops=operations()
        self.assertGreater(len(ops),50)
        env={o.auth_env:"credential" for o in ops if o.auth_env}
        env.update({o.base_env:"https://example.invalid" for o in ops if o.base_env})
        http=Transport({"ok":True})
        cat=Catalog(ops,http,env)
        for op in ops:
            with self.subTest(op=op.id):
                args={a:{} if a=="body" else "test" for a in op.schema()["required"]}
                await cat.call(op.id,args,allow_write=True)
                method,url,headers,body=http.calls[-1]
                self.assertEqual(method,op.method)
                self.assertTrue(url.startswith("https://"))
                self.assertNotIn("credential",url)
                if op.auth_env:
                    self.assertTrue(any("credential" in v or op.auth_kind=="basic" and v.startswith("Basic ") for v in headers.values()))
                if op.effect=="write":
                    with self.assertRaises(PermissionError): await cat.call(op.id,args)
        self.assertEqual(len(http.calls),len(ops))
    async def test_path_and_policy(self):
        transport=Transport({})
        o=Operation("t.get","test","test","test","GET","/items/{id}","https://example.invalid",query=("q",))
        c=Catalog([o],transport,{})
        await c.call("t.get",{"id":"a/b?x","q":"one & two"})
        self.assertEqual(transport.calls[0][1],"https://example.invalid/items/a%2Fb%3Fx?q=one+%26+two")
        with self.assertRaises(ValueError): await c.call("t.get",{"id":".."})
        with self.assertRaises(ValueError): await c.call("t.get",{"id":"a","extra":1})
    def test_openapi_import(self):
        spec={"paths":{"/widgets/{id}":{"get":{"operationId":"get","parameters":[{"in":"path","name":"id","required":True}]},
              "patch":{"operationId":"edit","requestBody":{"content":{"application/json":{}}}}}}}
        o=from_openapi(spec,namespace="demo",base_url="https://example.invalid")
        self.assertEqual([x.effect for x in o],["read","write"])
        self.assertEqual(o[1].schema()["required"],["body","id"])
        with self.assertRaises(ValueError): from_openapi(spec,namespace="bad",base_url="http://example.invalid")
    async def test_openai_family(self):
        for name,spec in PROVIDERS.items():
            if spec.protocol!="openai": continue
            env={spec.key_env:"key"} if spec.key_env else {}
            if spec.base_env: env[spec.base_env]="https://example.invalid/v1"
            t=Transport({"choices":[{"message":{"content":"ok"}}],"usage":{"total_tokens":2}})
            reply=await ProviderModel(name,"test",transport=t,environ=env).complete([{"role":"user","content":"hello"}],[])
            self.assertEqual(reply.text,"ok")
            self.assertTrue(t.calls[-1][1].endswith("/chat/completions"))
    async def test_anthropic_tools(self):
        t=Transport({"content":[{"type":"tool_use","id":"x","name":"read","input":{"id":1}}],
                     "usage":{"input_tokens":3,"output_tokens":4}})
        model=ProviderModel("anthropic","test",transport=t,environ={"ANTHROPIC_API_KEY":"key"})
        reply=await model.complete([{"role":"system","content":"system"},{"role":"user","content":"hello"}],[])
        self.assertEqual(reply.calls[0].arguments,{"id":1})
        self.assertEqual(reply.usage["total_tokens"],7)
        self.assertEqual(t.calls[0][3]["system"],"system")
    async def test_gemini_tools(self):
        t=Transport({"candidates":[{"content":{"parts":[{"functionCall":{"name":"read","args":{"id":1}}}]}}],
                    "usageMetadata":{"totalTokenCount":7}})
        reply=await ProviderModel("gemini","test",transport=t,environ={"GEMINI_API_KEY":"key"}).complete([{"role":"user","content":"hi"}],[])
        self.assertEqual(reply.calls[0].name,"read")
        self.assertTrue(t.calls[0][1].endswith(":generateContent"))
    async def test_routing(self):
        class M:
            def __init__(self,fail): self.fail=fail
            async def complete(self,*_):
                if self.fail: raise ConnectorError("unavailable",retryable=True)
                return Reply("fallback")
        self.assertEqual((await RoutingModel([M(True),M(False)]).complete([],[])).text,"fallback")
    async def test_protocol_client_fixtures(self):
        def rpc(method,url,headers,body):
            result={"tools":[{"name":"echo"}]} if body["method"]=="tools/list" else {"kind":"message"}
            return {"jsonrpc":"2.0","id":body["id"],"result":result}
        t=Transport(rpc)
        client=MCPHTTP("https://example.invalid/mcp",transport=t)
        self.assertEqual(await client.list_tools(),[{"name":"echo"}])
        self.assertEqual(t.calls[-1][3]["params"]["_meta"]["io.modelcontextprotocol/protocolVersion"],MCP_VERSION)
        a2a=A2AClient("https://example.invalid/a2a",transport=t)
        self.assertEqual((await a2a.send("hello"))["kind"],"message")
    async def test_framework_adapters(self):
        from types import SimpleNamespace
        class FakeGraph:
            async def ainvoke(self,inputs): return inputs
        class FakeCrew:
            async def kickoff_async(self,inputs): return SimpleNamespace(json_dict=inputs)
        class FakeRunner:
            @staticmethod
            async def run(agent,prompt): return SimpleNamespace(final_output=prompt)
        class FakeTeam:
            async def run(self,task): return SimpleNamespace(messages=[{"text":task}],stop_reason="done")
        self.assertEqual(await langgraph(FakeGraph())({"x":1}),{"x":1})
        self.assertEqual(await crewai(FakeCrew())({"x":1}),{"x":1})
        self.assertEqual(await openai_agents(None,FakeRunner)({"prompt":"hi"}),{"output":"hi"})
        self.assertEqual((await autogen(FakeTeam())({"prompt":"hi"}))["messages"],[{"text":"hi"}])
        class FakeADK:
            async def run_async(self,**kwargs):
                yield {"content":kwargs["new_message"]}
        self.assertEqual(await google_adk(FakeADK(),lambda x:x)({"prompt":"hi","user_id":"u","session_id":"s"}),{"events":[{"content":"hi"}]})
