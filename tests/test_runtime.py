import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from relaygraph import *
from relaygraph.demo import demo_graph
from relaygraph.report import render

async def noop(c):
    return c.inputs

class Runtime(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.store=Store()
        self.addCleanup(self.store.close)
    def test_graph_validation(self):
        for nodes in [(Node("a",noop,("x",)),),
                      (Node("a",noop,("b",)),Node("b",noop,("a",))),
                      (Node("a",noop),Node("a",noop))]:
            with self.assertRaises(GraphError):
                Graph(*nodes)
    async def test_pause_reopen_approve(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"r.sqlite"
            with Store(path) as db:
                result=await Runner(demo_graph(),db).run({"growth":.3,"incident_rate":.01})
                self.assertEqual(result.status,"paused")
                self.assertEqual(result.nodes["standard"],"skipped")
            with Store(path) as db:
                runner=Runner(demo_graph(),db)
                final=await runner.resume(result.run_id,{"release":True})
                self.assertEqual(final.status,"completed")
                self.assertIn("5%",final.outputs["release"]["decision"])
                again=await runner.resume(result.run_id)
                self.assertEqual(final,again)
                self.assertEqual(sum(e.get("node")=="risk" and e["type"]=="attempt"
                                     for e in db.events(result.run_id)),1)
    async def test_rejection(self):
        runner=Runner(demo_graph(),self.store)
        r=await runner.run({"growth":0,"incident_rate":0})
        self.assertEqual(r.nodes["mitigation"],"skipped")
        r=await runner.resume(r.run_id,{"release":False})
        self.assertEqual(r.nodes["release"],"skipped")
        self.assertNotIn("release",r.outputs)
    async def test_approval_validation(self):
        runner=Runner(demo_graph(),self.store)
        r=await runner.run({"growth":0,"incident_rate":0})
        with self.assertRaises(GraphError):
            await runner.resume(r.run_id,{"risk":True})
        with self.assertRaises(ValueError):
            await runner.resume(r.run_id,{"release":"yes"})
    async def test_parallel_and_isolation(self):
        barrier=asyncio.Event()
        entered=[]
        async def task(c):
            entered.append(c.node)
            if len(entered)==2:
                barrier.set()
            await asyncio.wait_for(barrier.wait(),1)
            c.inputs["mutated"]=True
            return c.outputs
        r=await Runner(Graph(Node("a",task),Node("b",task)),self.store,2).run({})
        self.assertEqual(r.outputs,{"a":{},"b":{}})
        self.assertEqual(self.store.load(r.run_id)[1]["inputs"],{})
    async def test_dependencies(self):
        async def finish(c):
            return c.outputs["a"]["x"]+1
        result=await Runner(Graph(Node("a",noop),Node("b",finish,("a",))),self.store).run({"x":1})
        self.assertEqual(result.outputs["b"],2)
    async def test_retry(self):
        attempts=[]
        async def flaky(c):
            attempts.append(c.operation_id)
            if len(attempts)==1: raise ValueError("transient")
            return 7
        r=await Runner(Graph(Node("a",flaky,retry=Retry(2,0))),self.store).run({})
        self.assertEqual(r.outputs["a"],7)
        self.assertEqual(len(set(attempts)),1)
    async def test_failed_branch_resume(self):
        ready=False
        async def task(c):
            if not ready: raise ValueError("bad")
            return 7
        runner=Runner(Graph(Node("a",task),Node("b",noop),Node("c",noop,("a",))),self.store)
        r=await runner.run({})
        self.assertEqual(r.status,"failed")
        self.assertEqual(r.nodes["b"],"done")
        self.assertEqual(r.nodes["c"],"waiting")
        ready=True
        r=await runner.resume(r.run_id,retry_failed=True)
        self.assertEqual(r.status,"completed")
        self.assertEqual(sum(e.get("node")=="b" and e["type"]=="attempt"
                             for e in self.store.events(r.run_id)),1)
    async def test_timeout(self):
        async def slow(c):
            await asyncio.sleep(1)
        r=await Runner(Graph(Node("slow",slow,timeout=.01)),self.store).run({})
        self.assertEqual(r.status,"failed")
        self.assertIn("TimeoutError",r.errors["slow"])
    async def test_predicate_skip_default(self):
        graph=Graph(Node("a",noop,when=lambda c:False),Node("b",noop,("a",)))
        r=await Runner(graph,self.store).run({})
        self.assertEqual(r.nodes,{"a":"skipped","b":"skipped"})
    async def test_version_mismatch(self):
        r=await Runner(Graph(Node("a",noop)),self.store).run({})
        with self.assertRaises(GraphError):
            await Runner(Graph(Node("a",noop),version="2"),self.store).resume(r.run_id)
    async def test_json_validation(self):
        async def bad(c): return object()
        r=await Runner(Graph(Node("a",bad)),self.store).run({})
        self.assertEqual(r.status,"failed")
    async def test_cancel_and_replay(self):
        event=asyncio.Event()
        async def wait(c):
            await event.wait()
            return 3
        runner=Runner(Graph(Node("a",wait)),self.store)
        work=asyncio.create_task(runner.run({},run_id="cancel-test"))
        await asyncio.sleep(.01)
        work.cancel()
        with self.assertRaises(asyncio.CancelledError): await work
        event.set()
        r=await runner.resume("cancel-test")
        self.assertEqual(r.outputs["a"],3)
    def test_memory_scope(self):
        self.store.remember("a","apple",{"fruit":"red"})
        self.store.remember("b","apple",{"fruit":"green"})
        self.assertEqual(self.store.recall("a","apple")["fruit"],"red")
        self.assertEqual(self.store.search("a","green"),[])
        self.assertEqual(self.store.search("a","fruit")[0]["key"],"apple")
    def test_optimistic_conflict(self):
        self.store.create("a","signature",{})
        self.store.save("a",{},0)
        with self.assertRaises(RuntimeError): self.store.save("a",{},0)
    async def test_report_escape(self):
        r=await Runner(Graph(Node("a",noop)),self.store).run({"x":"<script>alert(1)</script>"})
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"report.html"
            render(self.store,r.run_id,p)
            self.assertIn("&lt;script&gt;",p.read_text())
            self.assertNotIn("<script>",p.read_text())
