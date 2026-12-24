"""OpenAPI for the stable agent-facing workflow interface (not admin API)."""

def agent_openapi():
    obj={"type":"object","additionalProperties":True}
    str_schema={"type":"string"}
    def response(schema):
        return {"description":"Success","content":{"application/json":{"schema":schema}}}
    def route(operation, schema, description, parameters=None, body=None):
        value={"operationId":operation,"description":description,"security":[{"bearerAuth":[]}],
               "responses":{"200":response(schema),"400":{"description":"Invalid request"},"401":{"description":"Unauthenticated"},"403":{"description":"Denied"},"404":{"description":"Not found"},"409":{"description":"Conflict"},"429":{"description":"Rate exceeded"}}}
        if parameters: value["parameters"]=parameters
        if body: value["requestBody"]={"required":True,"content":{"application/json":{"schema":body}}}
        return value
    run_id={"name":"id","in":"path","required":True,"schema":str_schema}
    return {"openapi":"3.1.0","info":{"title":"RelayGraph Agent Workflow API","version":"1.0.0"},
      "components":{"securitySchemes":{"bearerAuth":{"type":"http","scheme":"bearer"}}},
      "paths":{
        "/api/assistants":{"get":route("listAssistants",{"type":"array","items":obj},"List allowed assistants")},
        "/api/chats":{"get":route("listChats",{"type":"array","items":obj},"List recent conversations"),
            "post":route("chat",{"type":"object","properties":{"id":str_schema,"thread":str_schema},"required":["id","thread"]},"Queue a conversation turn",body={"type":"object","properties":{k:str_schema for k in ("name","version","message","thread","key")},"required":["name","version","message"]})},
        "/api/chats/{id}":{"get":route("getChat",{"type":"array","items":obj},"Read conversation history",[run_id])},
        "/api/personal-memory":{"get":route("listPersonalMemory",{"type":"array","items":obj},"List memory in your own access-token scope"),
           "post":route("editPersonalMemory",obj,"Explicitly remember or forget a scoped entry. Do not store secrets.",body={"type":"object","properties":{"key":str_schema,"value":str_schema,"action":{"type":"string","enum":["remember","forget"]}},"required":["key"]})},
        "/api/capabilities":{"get":route("capabilities",obj,"Inspect supported capabilities")},
        "/api/usage":{"get":route("getUsage",obj,"Read submission count and request quota for scoped agent tokens only")},
        "/api/workflows":{"get":route("listWorkflows",{"type":"array","items":obj},"Discover registered permitted workflows")},
        "/api/jobs":{"post":route("submitWorkflow",{"type":"object","required":["id"],"properties":{"id":str_schema}},
           "Submit a registered workflow. External writes remain approval gated.",
           [{"name":"Idempotency-Key","in":"header","schema":{"type":"string","minLength":1,"maxLength":128}}],
           {"type":"object","required":["name","version"],"additionalProperties":False,
            "properties":{"name":str_schema,"version":str_schema,"inputs":obj}})},
        "/api/jobs/{id}":{"get":route("getRun",obj,"Inspect owned run and outputs",[run_id])},
        "/api/jobs/{id}/events":{"get":route("getRunEvents",{"type":"array","items":obj},"Read incremental run events",[run_id,{"name":"after","in":"query","schema":{"type":"integer","default":0}}])}
      }}
