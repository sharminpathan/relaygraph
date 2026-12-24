"""Prebuilt offline workflows. Real connectors can be added through the Studio."""
def release_review():
    return {"name":"release-review","version":"3","description":"Parallel evidence checks, conditional mitigation and a human release decision.",
    "input_schema":{"type":"object","properties":{"growth":{"type":"number"},"incident_rate":{"type":"number"}},"required":["growth","incident_rate"],"additionalProperties":False},
    "nodes":[
        {"id":"demand","kind":"value","config":{"value":{"growth":{"$ref":"inputs.growth"}}}},
        {"id":"reliability","kind":"value","config":{"value":{"incident_rate":{"$ref":"inputs.incident_rate"}}}},
        {"id":"risk","kind":"compare","needs":["demand","reliability"],"config":{"predicate":{"op":"any","items":[
            {"op":"gt","left":{"$ref":"outputs.demand.growth"},"right":.2},
            {"op":"gt","left":{"$ref":"outputs.reliability.incident_rate"},"right":.02}]}}},
        {"id":"mitigation","kind":"value","needs":["risk"],"when":{"op":"eq","left":{"$ref":"outputs.risk.passed"},"right":True},
         "config":{"value":{"plan":"Canary rollout at 5% traffic"}}},
        {"id":"standard","kind":"value","needs":["risk"],"when":{"op":"eq","left":{"$ref":"outputs.risk.passed"},"right":False},
         "config":{"value":{"plan":"Standard staged deployment"}}},
        {"id":"decision","kind":"value","needs":["mitigation","standard"],"join":"settled",
         "approval":"Approve the rollout recommendation?","config":{"value":{"decision":"Approved by operator"}}}
    ]}

def evidence_pipeline():
    return {"name":"evidence-pipeline","version":"2","description":"Collect evidence, persist it to run-scoped memory, retrieve it and verify a threshold.",
    "input_schema":{"type":"object","properties":{"availability":{"type":"number"},"service":{"type":"string"}},"required":["availability","service"],"additionalProperties":False},
    "nodes":[{"id":"evidence","kind":"value","config":{"value":{"availability":{"$ref":"inputs.availability"},"service":{"$ref":"inputs.service"}}}},
             {"id":"remember","kind":"memory","needs":["evidence"],"config":{"key":"service evidence","content":{"$ref":"outputs.evidence"}}},
             {"id":"retrieve","kind":"search","needs":["remember"],"config":{"query":"service evidence"}},
             {"id":"verify","kind":"verify","needs":["evidence","retrieve"],"config":{"predicate":{"op":"gte","left":{"$ref":"outputs.evidence.availability"},"right":.995}}}]}

TEMPLATES={"release-review":{"workflow":release_review(),"inputs":{"growth":.3,"incident_rate":.01}},
           "evidence-pipeline":{"workflow":evidence_pipeline(),"inputs":{"availability":.999,"service":"payments"}}}
TEMPLATES["report-artifact"]={"workflow":{"name":"report-artifact","version":"1","description":"Create a downloadable Markdown report locally.",
    "input_schema":{"type":"object","properties":{"report":{"type":"string"}},"required":["report"],"additionalProperties":False},
    "nodes":[{"id":"report","kind":"artifact","config":{"format":"md","name":"report.md","content":{"$ref":"inputs.report"}}}]},
    "inputs":{"report":"# Project update\n\n- Completed: initial review\n- Next: validate release"}}
