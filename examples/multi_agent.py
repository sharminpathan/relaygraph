"""Two independent tool-using agents and a reviewer; no API key needed."""
import asyncio
from relaygraph import Agent, Reply, ToolCall, Tool, ToolRegistry, Graph, Node, Runner, Store

class EvidenceModel:
    def __init__(self, tool): self.tool=tool
    async def complete(self,messages,tools):
        if messages[-1]["role"]=="tool":
            return Reply(messages[-1]["content"])
        return Reply(calls=(ToolCall("read",self.tool,{}),))

async def availability(): return {"uptime":0.999}
async def latency(): return {"p95_ms":73}

SCHEMA={"type":"object","properties":{},"additionalProperties":False}
registry=ToolRegistry(Tool("availability","Read service availability",SCHEMA,availability),
                      Tool("latency","Read service latency",SCHEMA,latency))
async def uptime_agent(c):
    return await Agent(EvidenceModel("availability"),registry,allowed=["availability"]).run("Check availability")
async def latency_agent(c):
    return await Agent(EvidenceModel("latency"),registry,allowed=["latency"]).run("Check latency")
async def reviewer(c):
    import json
    evidence={name:json.loads(result["text"])["value"] for name,result in c.outputs.items()}
    return {"approved": evidence["availability"]["uptime"]>=.995 and
                         evidence["latency"]["p95_ms"]<=100,"evidence":evidence}

async def main():
    graph=Graph(Node("availability",uptime_agent),Node("latency",latency_agent),
                Node("review",reviewer,("availability","latency")))
    with Store() as store:
        result=await Runner(graph,store).run({})
        print(result.outputs["review"])
        assert result.outputs["review"]["approved"]
if __name__=="__main__":
    asyncio.run(main())
