import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from relaygraph.platform import Database,Execution
from relaygraph.platform.server import create_server
from relaygraph.platform.protocols import MCP_VERSION

class Server(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.engine=Execution(Database(Path(self.tmp.name)/"server.sqlite"))
        self.token="test-token-1234567890"
        self.server=create_server(self.engine,self.token,port=0)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.server.server_close);self.addCleanup(self.server.shutdown)
        self.url=f"http://127.0.0.1:{self.server.server_port}"
    def get(self,path,body=None,auth=True):
        headers={"Authorization":"Bearer "+self.token} if auth else {}
        if body is not None: headers["Content-Type"]="application/json"
        with urlopen(Request(self.url+path,data=json.dumps(body).encode() if body is not None else None,headers=headers),timeout=5) as r:
            return r.read()
    def test_auth_and_assets(self):
        self.assertIn(b"RelayGraph Studio",self.get("/",auth=False))
        self.assertIn(b"Workflow",self.get("/app.js",auth=False))
        with self.assertRaises(HTTPError) as e:self.get("/api/jobs",auth=False)
        self.assertEqual(e.exception.code,401)
        self.assertGreater(len(json.loads(self.get("/api/catalog"))["operations"]),50)
    def test_run_and_mcp(self):
        templates=json.loads(self.get("/api/templates"))
        t=templates["release-review"]
        j=json.loads(self.get("/api/jobs",{"workflow":t["workflow"],"inputs":t["inputs"]}))["id"]
        self.assertEqual(json.loads(self.get("/api/jobs/"+j))["status"],"queued")
        req={"jsonrpc":"2.0","id":1,"method":"tools/list","params":{"_meta":{"io.modelcontextprotocol/protocolVersion":MCP_VERSION}}}
        result=json.loads(self.get("/mcp",req))
        self.assertEqual(len(result["result"]["tools"]),2)
        self.assertIn(b"relaygraph_jobs",self.get("/metrics"))
    def test_entire_api_approval_cycle(self):
        import asyncio,time
        from relaygraph.platform import Worker
        t=json.loads(self.get("/api/templates"))["release-review"]
        job=json.loads(self.get("/api/jobs",{"workflow":t["workflow"],"inputs":t["inputs"]}))["id"]
        async def work():
            worker=Worker(self.engine)
            while await worker.once():pass
        asyncio.run(work())
        self.assertEqual(json.loads(self.get("/api/jobs/"+job))["status"],"paused")
        self.get("/api/jobs/"+job+"/approve",{"node":"decision","allow":True})
        asyncio.run(work())
        r=json.loads(self.get("/api/jobs/"+job))
        self.assertEqual(r["status"],"completed")
        self.assertTrue(any(x["event"]=="approval_decided" for x in json.loads(self.get("/api/jobs/"+job+"/events"))))
