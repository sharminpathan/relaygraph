"""Minimal MCP stdio client for trusted, explicitly configured servers.

Supports initialize, tools/list (pagination), and tools/call. No server-initiated
requests, sampling, authentication, or HTTP transport.
"""
from __future__ import annotations
import asyncio
import json
from .agent import Tool
from .store import encode

class MCPClient:
    def __init__(self, command, *, timeout=15, protocol_version="2024-11-05"):
        if not command or isinstance(command,str):
            raise ValueError("Use an argv sequence, never a shell command")
        self.command,self.timeout,self.version=command,timeout,protocol_version
        self.proc=None
        self.lock=asyncio.Lock()
        self.counter=0
    async def __aenter__(self):
        self.proc=await asyncio.create_subprocess_exec(*self.command,stdin=asyncio.subprocess.PIPE,
                                    stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL)
        try:
            result=await self.request("initialize",{"protocolVersion":self.version,"capabilities":{},
                                                     "clientInfo":{"name":"relaygraph","version":"0.1.0"}})
            if result.get("protocolVersion")!=self.version:
                raise RuntimeError("MCP protocol version mismatch")
            await self._send({"jsonrpc":"2.0","method":"notifications/initialized"})
            return self
        except BaseException:
            await self.__aexit__()
            raise
    async def __aexit__(self,*_):
        if self.proc and self.proc.returncode is None:
            self.proc.terminate()
            try:
                await asyncio.wait_for(self.proc.wait(),2)
            except TimeoutError:
                self.proc.kill()
                await self.proc.wait()
    async def _send(self,message):
        self.proc.stdin.write((encode(message)+"\n").encode())
        await self.proc.stdin.drain()
    async def request(self,method,params):
        async with self.lock:
            async with asyncio.timeout(self.timeout):
                self.counter+=1
                ident=self.counter
                await self._send({"jsonrpc":"2.0","id":ident,"method":method,"params":params})
                while True:
                    line=await self.proc.stdout.readline()
                    if not line:
                        raise RuntimeError("MCP server closed stdout")
                    msg=json.loads(line)
                    if msg.get("id")!=ident:
                        if "method" in msg and "id" in msg:
                            await self._send({"jsonrpc":"2.0","id":msg["id"],
                                              "error":{"code":-32601,"message":"Method not supported"}})
                        continue
                    if "error" in msg:
                        raise RuntimeError(str(msg["error"]))
                    return msg["result"]
    async def tools(self):
        cursor=None
        seen=set()
        output=[]
        while True:
            reply=await self.request("tools/list",{"cursor":cursor} if cursor else {})
            for item in reply["tools"]:
                name=item["name"]
                # Avoid reserved-argument collisions: closure rather than default binding.
                def bind(tool_name):
                    async def execute(**arguments):
                        return await self.request("tools/call",{"name":tool_name,"arguments":arguments})
                    return execute
                output.append(Tool(name,item.get("description",""),item["inputSchema"],bind(name)))
            cursor=reply.get("nextCursor")
            if not cursor:
                return output
            if cursor in seen:
                raise RuntimeError("MCP pagination loop")
            seen.add(cursor)
