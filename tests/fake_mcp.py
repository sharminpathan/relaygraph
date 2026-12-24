"""Local protocol fixture, not an external MCP service."""
import json
import sys
for line in sys.stdin:
    req=json.loads(line)
    if "id" not in req:
        continue
    method=req["method"]
    if method=="initialize":
        result={"protocolVersion":"2024-11-05","capabilities":{"tools":{}},
                "serverInfo":{"name":"fixture","version":"1"}}
    elif method=="tools/list":
        name="echo2" if "cursor" in req["params"] else "echo"
        result={"tools":[{"name":name,"inputSchema":{"type":"object","properties":{"value":{"type":"string"}},
                                                    "required":["value"]}}]}
        if name=="echo":
            result["nextCursor"]="page2"
    elif method=="tools/call":
        result={"content":[{"type":"text","text":req["params"]["arguments"]["value"]}]}
    else:
        raise ValueError(method)
    print(json.dumps({"jsonrpc":"2.0","id":req["id"],"result":result}),flush=True)
