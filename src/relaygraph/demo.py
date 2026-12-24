"""Offline example: independent evidence, conditional routing, human review."""
from .graph import Graph, Node, Approval

async def demand(c):
    return {"growth": c.inputs["growth"]}
async def reliability(c):
    return {"incident_rate": c.inputs["incident_rate"]}
async def risk(c):
    return {"needs_review": c.outputs["demand"]["growth"] > 0.20 or
            c.outputs["reliability"]["incident_rate"] > 0.02}
async def mitigation(c):
    return {"plan": "Roll out to 5% of traffic, observe, then expand."}
async def standard(c):
    return {"plan": "Proceed with standard rollout."}
async def release(c):
    return {"decision":c.outputs.get("mitigation",c.outputs.get("standard"))["plan"]}

def demo_graph():
    return Graph(Node("demand",demand),Node("reliability",reliability),
                 Node("risk",risk,("demand","reliability")),
                 Node("mitigation",mitigation,("risk",),
                      when=lambda c:c.outputs["risk"]["needs_review"]),
                 Node("standard",standard,("risk",),
                      when=lambda c:not c.outputs["risk"]["needs_review"]),
                 Node("release",release,("mitigation","standard"),
                      when=lambda c:"mitigation" in c.outputs or "standard" in c.outputs,
                      approval=Approval("Approve proposed rollout plan?")),version="demo-1")
