"""MCP stdio adapter for registered workflows. Authorization is inherited from the SDK."""
import json
import sys
from ..sdk import Client, APIError

from ..agent_tools import AgentTools

VERSIONS={"2024-11-05","2025-03-26","2025-06-18","2025-11-25"}
def handle(message, client):
    if not isinstance(message,dict): return {"jsonrpc":"2.0","id":None,"error":{"code":-32600,"message":"Invalid request"}}
    ident=message.get("id")
    def result(value): return {"jsonrpc":"2.0","id":ident,"result":value}
    def error(code,msg): return {"jsonrpc":"2.0","id":ident,"error":{"code":code,"message":msg}}
    if message.get("jsonrpc")!="2.0": return error(-32600,"Invalid request")
    method=message.get("method")
    if "id" not in message: return None
    p=message.get("params",{})
    if not isinstance(p,dict): return error(-32602,"Invalid params")
    if method=="initialize":
        version=p.get("protocolVersion")
        return result({"protocolVersion":version if isinstance(version,str) and version in VERSIONS else "2025-11-25","capabilities":{"tools":{}},"serverInfo":{"name":"relaygraph","version":"0.5.0"}})
    if method=="ping": return result({})
    tools=AgentTools(client)
    if method=="tools/list": return result({"tools":tools.definitions()})
    if method!="tools/call": return error(-32601,"Unknown method")
    try:
        value=tools.call(p.get("name"),p.get("arguments",{}))
        return result({"content":[{"type":"text","text":json.dumps(value)}]})
    except ValueError: return error(-32602,"Invalid tool or arguments")
    except (APIError, OSError): return result({"isError":True,"content":[{"type":"text","text":"RelayGraph request failed; check server and arguments."}]})

def main():
    client=Client()
    for line in sys.stdin:
        try: response=handle(json.loads(line),client)
        except (ValueError,TypeError): response={"jsonrpc":"2.0","id":None,"error":{"code":-32700,"message":"Parse error"}}
        if response is not None: print(json.dumps(response),flush=True)

if __name__=="__main__": main()
