"""Model-assisted workflow proposal, deliberately separate from registration/execution."""
import uuid
from .spec import Workflow,KINDS
from .providers import PROVIDERS
from ..store import encode

def propose(execution,data):
    objective=data["objective"];provider=data["provider"];model=data["model"]
    if not isinstance(objective,str) or not 1<=len(objective.strip())<=8000 or provider not in PROVIDERS or not isinstance(model,str) or not 1<=len(model)<=200:
        raise ValueError("Invalid design request")
    operations=[{"id":o["id"],"effect":o["effect"],"schema":o["schema"]} for o in execution.catalog.list() if o["id"] in execution.enabled]
    modes=sorted(KINDS-({"sandbox"} if not execution.sandbox.enabled else set())-({"browser"} if not execution.browser.enabled else set())-({"web"} if not execution.research.hosts else set()))
    schema={"type":"object","properties":{"name":{"type":"string"},"version":{"type":"string"},"description":{"type":"string"},
             "nodes":{"type":"array","items":{"type":"object"}},"input_schema":{"type":"object"}},
             "required":["name","version","nodes"],"additionalProperties":False}
    instruction="""Design a portable RelayGraph workflow JSON, not executable Python or a shell command.
Each node has id, kind, needs (list of ancestor IDs), config, optional when, approval, retry, timeout.
Use {"$ref":"inputs.key"} or {"$ref":"outputs.ancestor.key"} for values.
Kinds: value config {value}, transform {op: collect|merge|sum|format|notes,values:[]}, compare and verify {predicate:{op:eq,left:...,right:...}}, connector {operation,arguments}, agent {models:[{provider,model}],prompt,tools:[]}, artifact {format:md|txt|csv|json|html,name,content}, web {url}, memory {key,content}, search {query}, framework {adapter,inputs}, sandbox {code,inputs}, browser {actions:[{op:goto,url}, {op:read,selector}]}.
Use only configured capabilities and allowed connector IDs in the supplied inventory. Write actions and sandbox/browser executions require review. Do not invent keys or credentials.
Return only one JSON workflow object. Human review and actual registration will occur separately."""
    w=Workflow.parse({"name":"design-"+uuid.uuid4().hex,"version":"1","nodes":[{"kind":"agent","id":"draft","config":{
        "models":[{"provider":provider,"model":model,"max_output":4096}],"prompt":{"$ref":"inputs.request"},"system":instruction,"tools":[],"output_schema":schema}}]})
    prompt=encode({"objective":objective,"allowed_node_kinds":modes,"allowed_operations":operations,
                   "frameworks":[{"adapter":k,"effect":v[1]} for k,v in execution.frameworks.adapters.items()],
                   "provider":provider,"model":model,"schema":schema})
    if len(prompt)>150_000: raise ValueError("Design inventory too large")
    with execution.db.tx() as c:
        ident=execution.db._submit(c,w,{"request":prompt},execution.effects(w))
    return {"id":ident}
