"""Interoperability endpoints for pinned protocol subsets; no implicit discovery/execution."""
from __future__ import annotations
import asyncio
import uuid
from .catalog import checked_base, HTTP, ConnectorError

MCP_VERSION="2026-07-28"

class MCPHTTP:
    """Stateless MCP 2026-07-28 JSON response subset. SSE servers are not supported."""
    def __init__(self,endpoint,token=None,transport=None,allow_local=False):
        self.endpoint=checked_base(endpoint,allow_local)
        self.headers={"Authorization":"Bearer "+token} if token else {}
        self.http=transport or HTTP()
    async def request(self,method,params=None):
        ident=uuid.uuid4().hex
        body={"jsonrpc":"2.0","id":ident,"method":method,"params":{**(params or {}),
              "_meta":{"io.modelcontextprotocol/protocolVersion":MCP_VERSION,
                       "io.modelcontextprotocol/clientCapabilities":{},
                       "io.modelcontextprotocol/clientInfo":{"name":"relaygraph","version":"0.5.0"}}}}
        r=await self.http.request("POST",self.endpoint,self.headers,body)
        if not isinstance(r,dict) or r.get("id")!=ident: raise ConnectorError("Invalid MCP response")
        if "error" in r: raise ConnectorError("MCP server rejected request")
        return r["result"]
    async def list_tools(self):
        tools=[]; cursor=None; seen=set()
        for _ in range(100):
            r=await self.request("tools/list",{"cursor":cursor} if cursor else {})
            tools+=r.get("tools",[])
            cursor=r.get("nextCursor")
            if not cursor: return tools
            if cursor in seen: raise ConnectorError("MCP pagination loop")
            seen.add(cursor)
        raise ConnectorError("MCP pagination limit")
    async def call(self,name,arguments):
        r=await self.request("tools/call",{"name":name,"arguments":arguments})
        if r.get("isError"): raise ConnectorError("MCP tool returned error",uncertain=True)
        return r

class A2AClient:
    """Explicitly configured JSON-RPC A2A 0.3 message/send subset."""
    def __init__(self,endpoint,token=None,transport=None,allow_local=False):
        self.endpoint=checked_base(endpoint,allow_local)
        self.headers={"Authorization":"Bearer "+token} if token else {}
        self.http=transport or HTTP()
    async def send(self,text):
        ident=uuid.uuid4().hex
        req={"jsonrpc":"2.0","id":ident,"method":"message/send","params":{"message":{
            "kind":"message","role":"user","messageId":uuid.uuid4().hex,"parts":[{"kind":"text","text":text}]}}}
        r=await self.http.request("POST",self.endpoint,self.headers,req)
        if r.get("id")!=ident or "error" in r: raise ConnectorError("A2A request failed",uncertain=True)
        return r["result"]

def handle_mcp(message,execution):
    """Expose only read-only platform inspection tools; no external operations."""
    ident=message.get("id")
    method=message.get("method")
    def result(value):
        return {"jsonrpc":"2.0","id":ident,"result":{**value,"_meta":{
            "io.modelcontextprotocol/protocolVersion":MCP_VERSION,
            "io.modelcontextprotocol/serverInfo":{"name":"relaygraph","version":"0.5.0"}}}}
    def error(code,text):
        return {"jsonrpc":"2.0","id":ident,"error":{"code":code,"message":text}}
    params=message.get("params",{})
    if not isinstance(params,dict) or message.get("jsonrpc")!="2.0": return error(-32600,"Invalid request")
    meta=params.get("_meta",{})
    if not isinstance(meta,dict) or meta.get("io.modelcontextprotocol/protocolVersion")!=MCP_VERSION:
        return error(-32602,"Unsupported protocol version")
    if method=="tools/list":
        return result({"tools":[{"name":"list_runs","description":"List local RelayGraph runs","inputSchema":{"type":"object","properties":{}}},
                                {"name":"get_run","description":"Get run status and outputs","inputSchema":{"type":"object",
                                    "properties":{"id":{"type":"string"}},"required":["id"]}}]})
    if method=="tools/call":
        try:
            name=params["name"]; args=params.get("arguments",{})
            if name=="list_runs": data=execution.db.jobs()
            elif name=="get_run": data=execution.db.job(args["id"])
            else: return error(-32602,"Unknown tool")
            from ..store import encode
            return result({"content":[{"type":"text","text":encode(data)}]})
        except (KeyError,TypeError): return error(-32602,"Invalid arguments")
    return error(-32601,"Method not found")
