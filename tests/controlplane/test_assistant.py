import asyncio
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch, AsyncMock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from relaygraph.platform import Database, Execution, Worker
from relaygraph.platform.gateway import AgentAccess
from relaygraph.platform.server import create_server
from relaygraph.sdk import Client, APIError
from relaygraph.channels import Bridge, slack_event, telegram_event

class Assistant(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"runs.sqlite"
        self.engine=Execution(Database(self.path))
        self.admin="test-admin-"+"a"*32
        self.tokens=["b"*32,"c"*32]
        allowed=frozenset({("notes-organizer","1"),("writer","1")})
        agents=[AgentAccess(t,allowed,"agent:"+str(i)) for i,t in enumerate(self.tokens)]
        self.server=create_server(self.engine,self.admin,port=0,agents=agents)
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url="http://127.0.0.1:"+str(self.server.server_port)
        self.client=Client(self.url,self.admin)
        self.a,self.b=[Client(self.url,t) for t in self.tokens]
    def drain(self):
        async def flush():
            while await Worker(self.engine).once(): pass
        asyncio.run(flush())
    def test_threads(self):
        t=self.a.chat("notes-organizer","1","TODO: ship",key="stable")
        self.assertEqual(t,self.a.chat("notes-organizer","1","TODO: ship",key="stable"))
        for action,status in [(lambda:self.b.history(t["thread"]),404),
                (lambda:self.b.chat("notes-organizer","1","x",thread=t["thread"]),404),
                (lambda:self.a.chat("notes-organizer","1","x",thread=t["thread"]),409),
                (lambda:self.a.chat("notes-organizer","1","x",key="stable"),409),
                (lambda:self.a.create_assistant(name="hack"),403)]:
            with self.assertRaises(APIError) as err: action()
            self.assertEqual(err.exception.status,status)
        self.drain()
        self.assertEqual(self.b.chats(),[])
        self.assertIn("Action items",self.a.history(t["thread"])[0]["output"])
        self.assertEqual(self.a.run(t["id"])["status"],"completed")
        self.engine.db=Database(self.path)
        self.assertEqual(self.a.chats()[0]["thread"],t["thread"])
    def test_model_http(self):
        prompts=[]
        class Fixture(BaseHTTPRequestHandler):
            def do_POST(self):
                prompts.append(json.loads(self.rfile.read(int(self.headers["Content-Length"])))["messages"])
                self.send_response(200);self.end_headers()
                self.wfile.write(b'{"choices":[{"message":{"content":"fixture answer"}}]}')
        model=ThreadingHTTPServer(("127.0.0.1",0),Fixture)
        threading.Thread(target=model.serve_forever,daemon=True).start()
        self.addCleanup(model.server_close);self.addCleanup(model.shutdown)
        with patch.dict(os.environ,{"OLLAMA_BASE_URL":f"http://127.0.0.1:{model.server_port}/v1"}):
            self.client.create_assistant(name="writer",version="1",provider="ollama",model="fake",instructions="Make notes")
            turn=self.a.chat("writer","1","remember project Sky")
            self.drain()
            self.a.chat("writer","1","what project?",thread=turn["thread"])
            self.drain()
            self.assertEqual(len(prompts),2)
            self.assertIn("project Sky",prompts[-1][-1]["content"])
            self.assertIn("fixture answer",prompts[-1][-1]["content"])
            self.assertEqual(self.a.history(turn["thread"])[-1]["output"],"fixture answer")
            with self.assertRaises(APIError): self.client.create_assistant(name="bad",version="1",provider="ollama",model="x",tools=["disabled.tool"])
    def test_channels(self):
        with self.assertRaises(ValueError): Bridge(self.client,":memory:","slack",{"1"},"notes-organizer","1")
        bridge=Bridge(self.a,":memory:","slack",{"1"},"notes-organizer","1")
        self.addCleanup(bridge.db.close)
        stop=threading.Event()
        worker=threading.Thread(target=lambda:asyncio.run(Worker(self.engine).run(stop)),daemon=True)
        worker.start();self.addCleanup(worker.join,3);self.addCleanup(stop.set)
        event=dict(user="1",ts="12.3",text="TODO: test",channel_type="im")
        for change in [dict(user="2"),dict(channel_type="channel"),dict(bot_id="T")]:
            self.assertIsNone(slack_event(bridge,{**event,**change}))
        self.assertIn("Action items",slack_event(bridge,event))
        self.assertIsNone(slack_event(bridge,event))
        self.assertIn("new conversation",bridge.reply("1","12.5","/new"))
        tg=Bridge(self.b,":memory:","telegram",{"42"},"notes-organizer","1")
        self.addCleanup(tg.db.close)
        msg=SimpleNamespace(chat=SimpleNamespace(type="private"),from_user=SimpleNamespace(id=42,is_bot=False),text="Decision: launch",reply_text=AsyncMock())
        update=SimpleNamespace(message=msg,update_id=2)
        asyncio.run(telegram_event(tg,update))
        self.assertIn("Decisions",msg.reply_text.await_args.args[0])
        msg.chat.type="group";update.update_id=3
        asyncio.run(telegram_event(tg,update))
        msg.reply_text.assert_awaited_once()
    def test_js_chat(self):
        code="""import {Client} from './sdk/js/index.js';
        const c=new Client({url:process.env.URL,token:process.env.TOKEN});
        const turn=await c.chat("notes-organizer","1","Decision: release");
        const history=await c.history(turn.thread);
        if(history[0].job!==turn.id)throw Error("Missing run");"""
        subprocess.run(["node","--input-type=module","-e",code],cwd=Path(__file__).resolve().parents[2],env={**os.environ,"URL":self.url,"TOKEN":self.tokens[0]},check=True,timeout=10)
