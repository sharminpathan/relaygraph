"""Provider-neutral function tools backed by an existing scoped SDK client."""
from copy import deepcopy

TOOLS=[
    {"name":"relaygraph_workflows","description":"Discover permitted registered workflows and input contracts","inputSchema":{"type":"object","properties":{},"additionalProperties":False}},
    {"name":"relaygraph_submit","description":"Queue a registered workflow; external writes still require operator approval","inputSchema":{"type":"object","properties":{"name":{"type":"string"},"version":{"type":"string"},"inputs":{"type":"object"},"key":{"type":"string"}},"required":["name","version"],"additionalProperties":False}},
    {"name":"relaygraph_run","description":"Inspect a workflow run, status and outputs","inputSchema":{"type":"object","properties":{"id":{"type":"string"}},"required":["id"],"additionalProperties":False}},
    {"name":"relaygraph_assistants","description":"List permitted chat assistants","inputSchema":{"type":"object","properties":{},"additionalProperties":False}},
    {"name":"relaygraph_chat","description":"Queue a message. Return thread and job IDs. Inspect with relaygraph_run.","inputSchema":{"type":"object","properties":{k:{"type":"string"} for k in ("name","version","message","thread","key")},"required":["name","version","message"],"additionalProperties":False}},
]

class AgentTools:
    def __init__(self,client):
        self.client=client
    def definitions(self,format="mcp"):
        if format=="mcp": return deepcopy(TOOLS)
        if format=="openai":
            return [{"type":"function","function":{"name":t["name"],"description":t["description"],"parameters":deepcopy(t["inputSchema"])}} for t in TOOLS]
        if format=="anthropic":
            return [{"name":t["name"],"description":t["description"],"input_schema":deepcopy(t["inputSchema"])} for t in TOOLS]
        raise ValueError("Unknown tool format")
    def call(self,name,args):
        tool=next((t for t in TOOLS if t["name"]==name),None)
        if tool is None: raise ValueError("Unknown tool")
        schema=tool["inputSchema"]
        if not isinstance(args,dict) or set(args)-set(schema["properties"]) or set(schema.get("required",[]))-set(args):
            raise ValueError("Invalid arguments")
        for key,value in args.items():
            if not isinstance(value,{"string":str,"object":dict}[schema["properties"][key]["type"]]):
                raise ValueError("Invalid argument type")
        if name=="relaygraph_workflows": return self.client.workflows()
        if name=="relaygraph_submit": return {"id":self.client.submit(**args)}
        if name=="relaygraph_assistants": return self.client.assistants()
        if name=="relaygraph_chat": return self.client.chat(**args)
        return self.client.run(args["id"])
