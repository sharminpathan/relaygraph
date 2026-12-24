import unittest
import tempfile
from pathlib import Path
from relaygraph import Reply
from relaygraph.platform import Database,Execution,Worker,Workflow
from relaygraph.platform.telemetry import otlp_payload

class FixtureModel:
    def __init__(self,key,calls):self.key=key;self.calls=calls
    async def complete(self,messages,tools):
        self.calls.append(self.key)
        return Reply('{"answer":"verified","confidence":0.9}',usage={"total_tokens":10})

class Intelligence(unittest.IsolatedAsyncioTestCase):
    async def test_cost_routing_structured_verification_and_trace(self):
        with tempfile.TemporaryDirectory() as d:
            calls=[];db=Database(Path(d)/"x.sqlite")
            engine=Execution(db,model_factory=lambda cfg:FixtureModel(cfg["model"],calls))
            workflow=Workflow.parse({"name":"routing","version":"1","nodes":[
                {"id":"agent","kind":"agent","config":{"models":[
                    {"provider":"openai","model":"expensive","input_per_million":20,"output_per_million":20},
                    {"provider":"openai","model":"cheap","input_per_million":1,"output_per_million":1}],
                    "route_policy":"cost","prompt":"Check","output_schema":{"type":"object","properties":{"answer":{"type":"string"},"confidence":{"type":"number"}},"required":["answer","confidence"]}}},
                {"id":"check","kind":"verify","needs":["agent"],"config":{"predicate":{"op":"gte","left":{"$ref":"outputs.agent.structured.confidence"},"right":.8}}}
            ]})
            job=engine.submit(workflow,{})
            worker=Worker(engine)
            while await worker.once():pass
            self.assertEqual(calls,["cheap"])
            self.assertEqual(db.job(job)["status"],"completed")
            spans=otlp_payload(db,job)["resourceSpans"][0]["scopeSpans"][0]["spans"]
            self.assertEqual(len(spans),2)
            self.assertNotIn("verified",str(spans))
