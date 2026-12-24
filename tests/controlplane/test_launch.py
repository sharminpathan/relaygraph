import asyncio, hashlib, hmac, json, os, shutil, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from concurrent.futures import ThreadPoolExecutor
from relaygraph.sdk import Client, APIError
from relaygraph.platform import Database, Execution, Worker
from relaygraph.platform.server import create_server
from relaygraph.platform.gateway import Webhook, AgentAccess
from relaygraph.platform.stdio_gateway import handle

class Launch(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.engine=Execution(Database(Path(self.tmp.name)/"db.sqlite"))
        self.token="launch-test-administrator-token"
        self.secret="launch-test-webhook-key-1234567890"
        self.agent_token="launch-agent-token-12345678901234567890"
        self.agent2_token="launch-agent-two-token-1234567890123456"
        self.limited_token="launch-limited-token-1234567890123456"
        self.server=create_server(self.engine,self.token,port=0,webhooks={"event":Webhook("hook","1",self.secret)},agents=[AgentAccess(self.agent_token,frozenset({("hook","1"),("protected","1")}),"agent:one"),AgentAccess(self.agent2_token,frozenset({("hook","1")}),"agent:two"),AgentAccess(self.limited_token,frozenset({("hook","1")}),"agent:limited",1)])
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.server.server_close);self.addCleanup(self.server.shutdown)
        self.url=f"http://127.0.0.1:{self.server.server_port}"
        self.client=Client(self.url,self.token)
        self.workflow={"name":"hook","version":"1","nodes":[{"id":"answer","kind":"value","config":{"value":{"$ref":"inputs.event"}}}]}
        self.client.register(self.workflow)
    def drain(self):
        async def work():
            worker=Worker(self.engine)
            while await worker.once(): pass
        asyncio.run(work())
    def test_sdk_lifecycle(self):
        self.assertTrue(self.client.capabilities()["idempotency"])
        self.assertGreater(len(self.client.catalog()["operations"]),50)
        self.assertEqual(self.client.workflows()[0]["name"],"hook")
        j=self.client.submit("hook","1",{"event":42},key="once")
        self.assertEqual(j,self.client.submit("hook","1",{"event":42},key="once"))
        with self.assertRaises(APIError) as e: self.client.submit("hook","1",{"event":43},key="once")
        self.assertEqual(e.exception.status,409)
        with self.assertRaises(APIError) as e: self.client.submit_workflow({**self.workflow,"name":"should-not-register"},{"event":42},key="once")
        self.assertEqual(e.exception.status,409)
        self.assertNotIn("should-not-register",[w["name"] for w in self.client.workflows()])
        self.drain()
        result=self.client.wait(j)
        self.assertEqual(result["status"],"completed")
        self.assertEqual(result["tasks"][0]["output"],42)
        ev=self.client.events(j)
        self.assertEqual(self.client.events(j,ev[-1]["seq"]),[])
        with self.assertRaises(APIError) as e: Client(self.url,"wrong").jobs()
        self.assertEqual(e.exception.status,401)
        with self.assertRaises(ValueError): Client("http://example.org","secret")
    def test_scoped_agent(self):
        c=Client(self.url,self.agent_token)
        other=Client(self.url,self.agent2_token)
        self.client.register({"name":"private","version":"1","nodes":[{"id":"x","kind":"value","config":{"value":1}}]})
        self.assertEqual([x["name"] for x in c.workflows()],["hook"])
        own=c.submit("hook","1",{"event":42},key="same")
        self.assertNotEqual(own,other.submit("hook","1",{"event":42},key="same"))
        self.assertEqual(own,c.submit("hook","1",{"event":42},key="same"))
        for action,status in [(lambda:other.run(own),404),(lambda:c.submit("private","1"),403),(lambda:c.submit_workflow(self.workflow),403),(lambda:c.approve(own,"answer"),403),(lambda:c.jobs(),403),(lambda:c.register(self.workflow),403)]:
            with self.assertRaises(APIError) as e: action()
            self.assertEqual(e.exception.status,status)
        self.drain()
        self.assertEqual(c.run(own)["tasks"][0]["output"],42)
        self.assertTrue(c.events(own))
        self.assertEqual(c.usage()["submitted_runs"],1)
        self.assertEqual(other.usage()["submitted_runs"],1)
    def test_rate_limit_and_openapi(self):
        c=Client(self.url,self.limited_token)
        self.assertEqual(c.usage()["request_limit_per_minute"],1)
        with self.assertRaises(APIError) as err: c.workflows()
        self.assertEqual(err.exception.status,429)
        with urlopen(self.url+"/openapi.json") as r: schema=json.load(r)
        self.assertEqual(schema["openapi"],"3.1.0")
        self.assertIn("/api/jobs/{id}",schema["paths"])
    def test_durable_idempotency(self):
        from relaygraph.platform import Workflow
        j=self.client.submit("hook","1",{"event":"restart"},key="restart")
        reloaded=Execution(Database(Path(self.tmp.name)/"db.sqlite"))
        self.assertEqual(reloaded.submit(Workflow.parse(self.workflow),{"event":"restart"},key="restart"),j)
    def test_scoped_agent_cannot_approve(self):
        self.client.register({"name":"protected","version":"1","nodes":[{"id":"gate","kind":"value","approval":"Operator review","config":{"value":42}}]})
        c=Client(self.url,self.agent_token)
        j=c.submit("protected","1")
        self.drain()
        self.assertEqual(self.client.wait(j)["status"],"paused")
        self.assertEqual(c.run(j)["status"],"paused")
        with self.assertRaises(APIError) as e: c.approve(j,"gate")
        self.assertEqual(e.exception.status,403)
        self.client.approve(j,"gate");self.drain()
        self.assertEqual(self.client.wait(j)["status"],"completed")
    def test_input_contract(self):
        t=self.client.templates()["evidence-pipeline"]
        w=t["workflow"];self.client.register(w)
        for invalid in [{"availability":"high","service":"x"},{"availability":1},{"availability":True,"service":"x"},{"availability":1,"service":"x","extra":0}]:
            with self.assertRaises(APIError) as e:self.client.submit(w["name"],w["version"],invalid)
            self.assertEqual(e.exception.status,400)
        with self.assertRaises(APIError) as e:self.client.schedule(w["name"],w["version"],10,{"availability":1})
        self.assertEqual(e.exception.status,400)
        self.assertEqual(self.client.jobs(),[])
        j=self.client.submit(w["name"],w["version"],t["inputs"])
        self.drain()
        self.assertEqual(self.client.run(j)["status"],"completed")
    def test_concurrent_duplicates(self):
        with ThreadPoolExecutor(8) as pool:
            ids=list(pool.map(lambda _:self.client.submit("hook","1",{"event":"hello"},key="race"),range(20)))
        self.assertEqual(len(set(ids)),1)
        self.assertEqual(len(self.client.jobs()),1)
    def send_hook(self,event="id-1",payload=None,stamp=None,signature=None):
        raw=json.dumps({"message":"hello"} if payload is None else payload).encode()
        stamp=str(int(time.time()) if stamp is None else stamp)
        sig=signature or "sha256="+hmac.new(self.secret.encode(),("event."+stamp+"."+event+".").encode()+raw,hashlib.sha256).hexdigest()
        req=Request(self.url+"/hooks/event",data=raw,headers={"Content-Type":"application/json","X-RelayGraph-Timestamp":stamp,"X-RelayGraph-Event":event,"X-RelayGraph-Signature":sig})
        with urlopen(req) as r: return json.load(r)["id"]
    def test_hook_signature_replay_and_conflict(self):
        j=self.send_hook()
        self.assertEqual(j,self.send_hook())
        for kwargs, status in [({"signature":"bad"},401),({"stamp":int(time.time())-301},401),({"payload":{"changed":True}},409)]:
            with self.assertRaises(HTTPError) as e: self.send_hook(**kwargs)
            self.assertEqual(e.exception.code,status)
            e.exception.close()
        self.drain()
        self.assertEqual(self.client.run(j)["tasks"][0]["output"],{"message":"hello"})
    def test_function_tools(self):
        from relaygraph.agent_tools import AgentTools
        tools=AgentTools(Client(self.url,self.agent_token))
        self.assertEqual(tools.definitions("openai")[0]["function"]["name"],"relaygraph_workflows")
        self.assertEqual(tools.definitions("anthropic")[0]["input_schema"]["type"],"object")
        self.assertEqual(tools.call("relaygraph_workflows",{})[0]["name"],"hook")
        j=tools.call("relaygraph_submit",{"name":"hook","version":"1","inputs":{"event":"function"}})["id"]
        self.drain()
        self.assertEqual(tools.call("relaygraph_run",{"id":j})["tasks"][0]["output"],"function")
    def test_mcp_stdio_real_process(self):
        commands=[{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25"}},{"jsonrpc":"2.0","method":"notifications/initialized"},{"jsonrpc":"2.0","id":2,"method":"tools/list"},{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"relaygraph_submit","arguments":{"name":"hook","version":"1","inputs":{"event":"mcp"}}}}]
        p=subprocess.run([sys.executable,"-m","relaygraph.platform.stdio_gateway"],input="\n".join(map(json.dumps,commands))+"\n",text=True,capture_output=True,env={**os.environ,"RELAYGRAPH_URL":self.url,"RELAYGRAPH_API_TOKEN":self.agent_token},timeout=10,check=True)
        rows=list(map(json.loads,p.stdout.splitlines()))
        self.assertEqual(len(rows),3)
        self.assertEqual(rows[0]["result"]["protocolVersion"],"2025-11-25")
        self.assertEqual({tool["name"] for tool in rows[1]["result"]["tools"]},{"relaygraph_workflows","relaygraph_submit","relaygraph_run","relaygraph_assistants","relaygraph_chat"})
        j=json.loads(rows[2]["result"]["content"][0]["text"])["id"]
        self.drain()
        self.assertEqual(self.client.run(j)["tasks"][0]["output"],"mcp")
        bad=handle({"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"relaygraph_submit","arguments":{"name":"hook","version":"1","approve":True}}},self.client)
        self.assertEqual(bad["error"]["code"],-32602)
    @unittest.skipUnless(shutil.which("node"),"Node unavailable")
    def test_js_sdk_live_http(self):
        root=Path(__file__).resolve().parents[2]
        script='''import {Client} from "./sdk/js/index.js";
const c=new Client({url:process.env.URL,token:process.env.TOKEN});
const id=await c.submit("hook","1",{event:"node"},"node-key");
if(id!==await c.submit("hook","1",{event:"node"},"node-key")) throw Error("idempotency");
if((await c.run(id)).status!=="queued") throw Error("status");
console.log(id);'''
        p=subprocess.run(["node","--input-type=module","-e",script],cwd=root,env={**os.environ,"URL":self.url,"TOKEN":self.token},text=True,capture_output=True,timeout=15,check=True)
        self.drain()
        self.assertEqual(self.client.run(p.stdout.strip())["tasks"][0]["output"],"node")
