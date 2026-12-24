import asyncio
import tempfile
import unittest
import time
import threading
from pathlib import Path
from relaygraph.platform import *
from relaygraph.platform.db import Conflict
from relaygraph.platform.templates import TEMPLATES
from relaygraph.platform.catalog import Catalog, Operation, ConnectorError
from relaygraph.platform.evaluation import run_suite
from relaygraph.platform.spec import predicate, SpecError, resolve
from relaygraph.platform.frameworks import FrameworkRegistry

def wf(nodes,name="test"):
    return Workflow.parse({"name":name,"version":"1","nodes":nodes})
def val(name,value,**kwargs):
    return {"id":name,"kind":"value","config":{"value":value},**kwargs}

class FakeHTTP:
    def __init__(self,result=None): self.calls=[];self.result=result
    async def request(self,*args):
        self.calls.append(args)
        if isinstance(self.result,Exception): raise self.result
        return self.result

class Control(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db=Database(Path(self.tmp.name)/"control.sqlite")
        self.engine=Execution(self.db)
    async def drain(self,engine=None):
        w=Worker(engine or self.engine)
        for _ in range(30):
            if not await w.once(): break
    def test_spec(self):
        for nodes in [[val("a",0,needs=["x"])],[val("a",0,needs=["b"]),val("b",0,needs=["a"])],
                      [val("a",{"$ref":"outputs.b.x"}),val("b",{})],
                      [val("a",0),val("a",1)]]:
            with self.assertRaises(SpecError): wf(nodes)
    def test_version(self):
        self.db.register(wf([val("a",1)]))
        with self.assertRaises(Conflict): self.db.register(wf([val("a",2)]))
    async def test_release(self):
        t=TEMPLATES["release-review"]
        j=self.engine.submit(Workflow.parse(t["workflow"]),t["inputs"])
        await self.drain()
        r=self.db.job(j)
        self.assertEqual(r["status"],"paused")
        self.assertEqual({x["node"]:x["state"] for x in r["tasks"]}["standard"],"skipped")
        self.db.decide(j,"decision",True)
        await self.drain()
        self.assertEqual(self.db.job(j)["status"],"completed")
    async def test_memory(self):
        t=TEMPLATES["evidence-pipeline"]
        j=self.engine.submit(Workflow.parse(t["workflow"]),t["inputs"])
        await self.drain(); r=self.db.job(j)
        self.assertEqual(r["status"],"completed")
        self.assertTrue(self.db.search(j,"service"))
        self.assertEqual(self.db.search("another","service"),[])
    async def test_verify_failure(self):
        t=TEMPLATES["evidence-pipeline"]
        j=self.engine.submit(Workflow.parse(t["workflow"]),{"availability":.9,"service":"x"})
        await self.drain()
        self.assertEqual(self.db.job(j)["status"],"failed")
    def test_fencing_and_replay(self):
        j=self.engine.submit(wf([val("a",1,retry={"attempts":2,"delay":0})]),{})
        first=self.db.claim("worker1",.025)
        time.sleep(.04)
        second=self.db.claim("worker2",1)
        self.assertEqual(second["attempt"],2)
        self.assertNotEqual(first["token"],second["token"])
        with self.assertRaises(Conflict): self.db.finish(first,output=1)
        self.db.finish(second,output=2)
        self.assertEqual(self.db.job(j)["tasks"][0]["output"],2)
    def test_exclusive_claim(self):
        j=self.engine.submit(wf([val("a",1)]),{})
        results=[]
        barrier=threading.Barrier(4)
        def take(i):
            barrier.wait(); results.append(self.db.claim(str(i),3))
        threads=[threading.Thread(target=take,args=(i,)) for i in range(4)]
        for t in threads:t.start()
        for t in threads:t.join()
        self.assertEqual(sum(x is not None for x in results),1)
    async def test_write_approval_and_uncertain(self):
        op=Operation("demo.write","Demo","Test","Write","POST","/write","https://example.invalid",effect="write",body=True)
        http=FakeHTTP(ConnectorError("timeout",retryable=True,uncertain=True))
        engine=Execution(self.db,Catalog([op],http),enabled=["demo.write"])
        j=engine.submit(wf([{"id":"a","kind":"connector","config":{"operation":op.id,"arguments":{"body":{"x":1}}},
                            "retry":{"attempts":3,"delay":0}}]),{})
        await self.drain(engine)
        self.assertEqual(self.db.job(j)["status"],"paused")
        self.assertEqual(len(http.calls),0)
        self.db.decide(j,"a",True)
        await self.drain(engine)
        self.assertEqual(self.db.job(j)["status"],"attention")
        self.assertEqual(len(http.calls),1)
    def test_expired_write(self):
        j=self.db.submit(wf([val("a",1)]),{},{"a":"write"})
        self.assertIsNone(self.db.claim("x",1))
        self.db.decide(j,"a",True)
        claim=self.db.claim("x",.02)
        time.sleep(.04)
        self.assertIsNone(self.db.claim("y",1))
        self.assertEqual(self.db.job(j)["status"],"attention")
        with self.assertRaises(Conflict): self.db.finish(claim,1)
    def test_reject_and_cancel(self):
        j=self.engine.submit(wf([val("a",1,approval="Approve?")]),{})
        self.db.claim("x")
        self.db.decide(j,"a",False)
        self.assertEqual(self.db.job(j)["tasks"][0]["state"],"skipped")
        j=self.engine.submit(wf([val("a",1)],name="cancel"),{})
        self.db.cancel(j)
        self.assertEqual(self.db.job(j)["status"],"cancelled")
    def test_vector_memory(self):
        self.db.remember("one","a","alpha",[1,0])
        self.db.remember("one","b","beta",[.3,1])
        self.assertEqual(self.db.search("one","",[1,0])[0]["key"],"a")
    def test_schedule_coalesces(self):
        w=wf([val("a",1)])
        s=self.db.schedule(w,{},5,first_at=time.time()-70)
        self.assertEqual(len(self.db.tick(self.engine.effects)),1)
        self.assertEqual(self.db.tick(self.engine.effects),[])
        self.db.disable_schedule(s)
        self.assertEqual(self.db.schedules()[0]["enabled"],0)
    async def test_evaluation(self):
        w=wf([val("a",{"x":{"$ref":"inputs.x"}})])
        r=await run_suite(self.engine,w,[{"name":"pass","inputs":{"x":1},"checks":[{"op":"eq","left":{"$ref":"outputs.a.x"},"right":1}]}])
        self.assertEqual(r["pass_rate"],1)
    async def test_framework_policy(self):
        reg=FrameworkRegistry()
        async def run(inputs): return {"output":inputs}
        reg.register("demo",run)
        engine=Execution(self.db,frameworks=reg)
        j=engine.submit(wf([{"id":"a","kind":"framework","config":{"adapter":"demo","inputs":{"x":1}}}]),{})
        await self.drain(engine)
        self.assertEqual(self.db.job(j)["status"],"paused")
        self.db.decide(j,"a",True)
        await self.drain(engine)
        self.assertEqual(self.db.job(j)["tasks"][0]["output"],{"output":{"x":1}})
    def test_write_tool_disallowed(self):
        op=Operation("demo.write","Demo","Test","Write","POST","/write","https://example.invalid",effect="write",body=True)
        e=Execution(self.db,Catalog([op]),enabled=[op.id])
        with self.assertRaises(PermissionError):
            e.submit(wf([{"id":"a","kind":"agent","config":{"tools":[op.id],"models":[{"provider":"openai","model":"fixture"}],"prompt":"test"}}]),{})
