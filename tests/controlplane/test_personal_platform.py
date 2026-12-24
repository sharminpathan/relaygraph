import asyncio
from concurrent.futures import ThreadPoolExecutor
import hashlib
import hmac
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch,MagicMock,AsyncMock
from types import SimpleNamespace

from relaygraph.agent import Reply,ToolCall
from relaygraph.platform import Database,Execution,Worker,Workflow
from relaygraph.platform import goals,personal,skills
from relaygraph.platform.artifacts import make,validate_records
from relaygraph.platform.db import Conflict
from relaygraph.platform.gateway import AgentAccess
from relaygraph.platform.server import create_server
from relaygraph.platform.sandbox import Sandbox
from relaygraph.platform.browser_actions import Browser
from relaygraph.platform.webresearch import Research,check_url,host_allowlist,public_ip
from relaygraph.sdk import Client,APIError
from relaygraph.whatsapp import Inbox,messages,server
from relaygraph.channels import Bridge,slack_event,telegram_event,discord_event

def workflow(name="output",kind="value",config=None,approval=None):
    node={"id":"task","kind":kind,"config":config if config is not None else {"value":42}}
    if approval:node["approval"]=approval
    return Workflow.parse({"name":name,"version":"1","nodes":[node]})

def drain(e):
    async def run():
        for _ in range(100):
            if not await Worker(e).once(): return
        raise AssertionError("Undrained queue")
    asyncio.run(run())

class Platform(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"db.sqlite";self.db=Database(self.path);self.e=Execution(self.db)
    def register(self,w):self.db.register(w);return w
    def plan(self,names,**kw):
        return {"title":"Reviewed plan","objective":"Ship the release","steps":[{"name":n,"version":"1","inputs":{}} for n in names],**kw}
    def test_goal_review_concurrent_progress_and_restart(self):
        self.register(workflow("first"));self.register(workflow("second"))
        g=goals.create(self.e,self.plan(["first","second"]))
        self.assertEqual(g["status"],"draft");self.assertEqual(goals.tick(self.e),[])
        goals.command(self.db,g["id"],"activate")
        with ThreadPoolExecutor(max_workers=6) as pool:
            jobs=sum(pool.map(lambda _:goals.tick(self.e),range(12)),[])
        self.assertEqual(len(jobs),1)
        goals.command(self.db,g["id"],"pause")
        drain(self.e);self.assertEqual(self.db.job(jobs[0])["status"],"completed")
        self.assertEqual(len(self.db.jobs()),1)
        self.e.db=Database(self.path)
        goals.command(self.e.db,g["id"],"resume");drain(self.e)
        self.assertEqual(goals.get(self.e.db,g["id"])["status"],"completed")
        self.assertEqual(len(self.e.db.jobs()),2)
        self.assertEqual([r["event"] for r in goals.events(self.db,g["id"])].count("step_submitted"),2)
    def test_denied_goal_blocks_and_recurring_coalesces(self):
        self.register(workflow("review",approval="Approve this action"));self.register(workflow("next"))
        g=goals.create(self.e,self.plan(["review","next"]));goals.command(self.db,g["id"],"activate");drain(self.e)
        job=goals.get(self.db,g["id"])["job"];self.assertEqual(self.db.job(job)["status"],"paused")
        self.assertEqual(self.db.job(job)["tasks"][0]["review"],{"value":42})
        self.db.decide(job,"task",False);drain(self.e)
        self.assertEqual(goals.get(self.db,g["id"])["status"],"blocked")
        self.assertEqual(len(self.db.jobs()),1)
        g=goals.create(self.e,self.plan(["next"],due=time.time()-600,interval=60))
        goals.command(self.db,g["id"],"activate");drain(self.e)
        after=goals.get(self.db,g["id"]);self.assertEqual(after["cycle"],1);self.assertGreater(after["due"],time.time()-1)
        self.assertEqual(len(self.db.jobs()),2)
        self.assertEqual(goals.tick(self.e),[])
    def test_plan_unknown_version_no_side_effect(self):
        with self.assertRaises(KeyError):goals.create(self.e,self.plan(["absent"]))
        self.assertEqual(goals.list_goals(self.db),[])
    def test_memory_limit_and_scope(self):
        personal.write(self.db,"a",{"key":"Preference: tone","value":"brief"})
        personal.write(self.db,"b",{"key":"Preference: tone","value":"long"})
        with self.db.connect() as c:
            self.assertEqual(personal.relevant(c,"a","hello")[0]["value"],"brief")
            self.assertEqual(personal.relevant(c,"b","hello")[0]["value"],"long")
            self.assertEqual(personal.relevant(c,"c","hello"),[])
        personal.write(self.db,"a",{"key":"Preference: tone","action":"forget"})
        self.assertEqual(personal.list_memory(self.db,"a"),[])
    def test_vault_ciphertext_rotation_and_scope(self):
        try:from cryptography.fernet import Fernet
        except ImportError:self.skipTest("Install vault extras")
        from relaygraph.platform.vault import Vault,CredentialEnvironment
        key=Fernet.generate_key();v=Vault(self.db,key,{"OPENAI_API_KEY","GITHUB_TOKEN"})
        v.set("OPENAI_API_KEY","secret-value-123456")
        self.assertEqual(CredentialEnvironment({},v)["OPENAI_API_KEY"],"secret-value-123456")
        self.assertEqual(CredentialEnvironment({"OPENAI_API_KEY":"env-wins"},v)["OPENAI_API_KEY"],"env-wins")
        with self.db.connect() as c:
            blob=c.execute("SELECT token FROM credential_vault").fetchone()[0];self.assertNotIn(b"secret-value",blob)
        with self.assertRaises(PermissionError):Vault(self.db,Fernet.generate_key(),{"OPENAI_API_KEY"}).get("OPENAI_API_KEY")
        with self.assertRaises(PermissionError):v.set("RELAYGRAPH_API_TOKEN","bad")
        v.remove("OPENAI_API_KEY");self.assertIsNone(v.get("OPENAI_API_KEY"))
    def test_skill_provenance_atomicity(self):
        secret="s"*40;trust={"Author":secret}
        m={"publisher":"Author","name":"reporter","version":"1","description":"Local report","workflows":[workflow().document]}
        bundle={"manifest":m,"signature":skills.signature(m,secret)}
        with self.assertRaises(PermissionError):skills.install(self.e,bundle,{})
        bad={**bundle,"signature":"a"*64}
        with self.assertRaises(PermissionError):skills.install(self.e,bad,trust)
        self.assertEqual(skills.install(self.e,bundle,trust)["workflows"],1)
        self.assertEqual(skills.install(self.e,bundle,trust)["workflows"],1)
        self.assertEqual(len(skills.discover(self.db)),1)
        m2={**m,"name":"other","workflows":[workflow("first").document,workflow("output",config={"value":99}).document]}
        with self.assertRaises(Conflict):skills.install(self.e,{"manifest":m2,"signature":skills.signature(m2,secret)},trust)
        self.assertEqual(len(self.db.workflows()),1);self.assertEqual(len(skills.discover(self.db)),1)
    def test_public_key_skill_signature(self):
        try:from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        except ImportError:self.skipTest("Install vault extras")
        import base64
        key=Ed25519PrivateKey.generate()
        private=base64.b64encode(key.private_bytes_raw()).decode()
        public=base64.b64encode(key.public_key().public_bytes_raw()).decode()
        manifest={"publisher":"Author","name":"signed","version":"1","description":"Public key verification","workflows":[workflow().document]}
        sig=skills.ed_signature(manifest,private)
        self.assertEqual(skills.install(self.e,{"manifest":manifest,"signature":sig},{"Author":{"ed25519":public}})["workflows"],1)
        with self.assertRaises(PermissionError):
            skills.install(self.e,{"manifest":{**manifest,"description":"tampered"},"signature":sig},{"Author":{"ed25519":public}})
    def test_artifacts_workflow_and_formula_protection(self):
        import base64
        w=workflow("artifact","artifact",{"name":"report.csv","format":"csv","content":[["Name","Value"],["=cmd",2]]})
        job=self.e.submit(w,{});drain(self.e);result=self.db.job(job)
        self.assertEqual(result["status"],"completed")
        record=result["tasks"][0]["output"]["artifacts"][0];raw=base64.b64decode(record["base64"])
        self.assertIn(b"'=cmd",raw);self.assertEqual(hashlib.sha256(raw).hexdigest(),record["sha256"])
        self.assertEqual(validate_records([record]),[record])
        with self.assertRaises(ValueError):make({"name":"../escape.md","format":"md","content":"x"})
        with self.assertRaises(ValueError):validate_records([record,record])
    def test_sandbox_policy_no_host_fallback_and_approval(self):
        w=workflow("sandboxed","sandbox",{"code":"print(1)"})
        with patch.dict(os.environ,{"RELAYGRAPH_SANDBOX_IMAGE":""}):
            with self.assertRaises(PermissionError):self.e.submit(w,{})
        sandbox=Sandbox("sha256:"+"a"*64)
        with patch("shutil.which",return_value="/usr/bin/docker"):
            cmd=sandbox.command("job")
            for flag in ("--network=none","--read-only","--cap-drop=ALL","--pull=never","--user=65534:65534"):self.assertIn(flag,cmd)
            self.assertNotIn("--volume",cmd);self.assertNotIn("--env",cmd)
        with patch("shutil.which",return_value=None):
            with self.assertRaises(PermissionError):sandbox.command("job")
        class Fixture:
            enabled=True
            execute=AsyncMock(return_value={"stdout":"1","artifacts":[]})
        e=Execution(self.db,sandbox=Fixture())
        job=e.submit(w,{});drain(e);self.assertEqual(self.db.job(job)["status"],"paused")
        e.sandbox.execute.assert_not_awaited()
        self.db.decide(job,"task",True);drain(e);e.sandbox.execute.assert_awaited_once()
        self.assertEqual(self.db.job(job)["status"],"completed")
    def test_browser_guard_and_no_execution_without_approval(self):
        config={"actions":[{"op":"goto","url":"https://example.com"},{"op":"read","selector":"main"}]}
        with self.assertRaises(PermissionError):Browser(endpoint="http://local",hosts={"example.com"},egress=False).validate(config)
        b=Browser(endpoint="http://local",hosts={"example.com"},egress=True);self.assertEqual(b.validate(config),config["actions"])
        with self.assertRaises(PermissionError):b.validate({"actions":[{"op":"goto","url":"https://evil.example"}]})
        with self.assertRaises(ValueError):b.validate({"actions":[config["actions"][0],{"op":"eval","script":"bad"}]})
        b.execute=AsyncMock(return_value={"url":"https://example.com","reads":[],"artifacts":[]})
        e=Execution(self.db,browser=b);job=e.submit(workflow("browser","browser",config),{});drain(e)
        b.execute.assert_not_awaited();self.assertEqual(self.db.job(job)["status"],"paused")
        self.db.decide(job,"task",False);drain(e);b.execute.assert_not_awaited()
    def test_web_dns_policy_and_pinned_text_extraction(self):
        hosts=host_allowlist("example.com")
        for url in ("http://example.com","https://example.com@evil.test","https://example.com:444/","https://127.0.0.1/","https://example.com.evil.test"):
            with self.assertRaises(PermissionError):check_url(url,hosts)
        for ip in ("127.0.0.1","169.254.169.254","10.0.0.1","224.0.0.1","::1"):
            with patch("socket.getaddrinfo",return_value=[(0,0,0,"",(ip,443))]):
                with self.assertRaises(PermissionError):public_ip("example.com")
        r=Research(hosts);fixture=MagicMock()
        response=fixture.getresponse.return_value;response.status=200
        response.getheader.side_effect=lambda k,d=None:"text/html" if k=="Content-Type" else d
        response.read1.side_effect=[b'<title>Report</title><p>Evidence</p><script>untrusted script</script><a href="/good">Link</a><a href="https://evil.test">Bad</a>',b'']
        with patch("relaygraph.platform.webresearch.public_ip",return_value="93.184.216.34"),patch("relaygraph.platform.webresearch.PinnedHTTPS",return_value=fixture) as pin:
            result=asyncio.run(r.read("https://example.com/a?q=1"))
            pin.assert_called_once_with("example.com","93.184.216.34")
        self.assertEqual(fixture.request.call_args.args[:2],("GET","/a?q=1"))
        self.assertIn("Evidence",result["text"]);self.assertNotIn("untrusted script",result["text"])
        self.assertEqual(result["links"],["https://example.com/good"])
    def test_egress_exact_connect_destination(self):
        from relaygraph.platform.egress import destination
        hosts={"example.com"}
        with patch("relaygraph.platform.egress.public_ip",return_value="93.184.216.34") as resolve:
            self.assertEqual(destination("example.com:443",hosts),("example.com","93.184.216.34"))
            resolve.assert_called_once_with("example.com")
        for target in ("example.com:80","evil.test:443","example.com@evil.test:443","example.com:443/","127.0.0.1:443"):
            with self.assertRaises(PermissionError):destination(target,hosts)
    def test_api_model_plans_memory_and_no_automatic_execution(self):
        prompts=[]
        plan=self.plan(["notes-organizer"]);plan["steps"][0]["inputs"]={"message":"TODO: draft"}
        class Fake:
            async def complete(self,messages,tools):
                prompt=messages[-1]["content"];prompts.append(prompt)
                if "workflows" in prompt and "schema" in prompt: return Reply(json.dumps(plan))
                if "allowed_node_kinds" in prompt:return Reply(json.dumps(workflow("made-by-model").document))
                return Reply("fixture")
        self.e.model_factory=lambda _:Fake()
        token="a"*32;scoped="b"*32
        server_obj=create_server(self.e,token,port=0,agents=[AgentAccess(scoped,frozenset({("testbot","1")}),"agent:alice")])
        t=threading.Thread(target=server_obj.serve_forever,daemon=True);t.start()
        self.addCleanup(server_obj.server_close);self.addCleanup(server_obj.shutdown)
        url="http://127.0.0.1:"+str(server_obj.server_port);admin=Client(url,token);agent=Client(url,scoped)
        admin.create_assistant(name="testbot",version="1",provider="ollama",model="fixture",personal_memory=True)
        admin.remember("Preference private","admin-only")
        agent.remember("Preference tone","concise")
        self.assertEqual(len(agent.memories()),1);agent.chat("testbot","1","hello");drain(self.e)
        self.assertIn("concise",prompts[-1]);self.assertNotIn("admin-only",prompts[-1])
        agent.forget("Preference tone");self.assertEqual(agent.memories(),[])
        with self.assertRaises(APIError) as denied:agent.goals()
        self.assertEqual(denied.exception.status,403)
        proposal=admin.propose_goal("Create notes","ollama","fixture");drain(self.e)
        out=admin.run(proposal["id"])["tasks"][0]["output"]["structured"];self.assertEqual(out,plan);self.assertEqual(admin.goals(),[])
        g=admin.create_goal(out);drain(self.e);self.assertEqual(admin.goal(g["id"])["status"],"draft")
        design=admin.propose_workflow("Design a value workflow","ollama","fixture");drain(self.e)
        self.assertEqual(admin.run(design["id"])["tasks"][0]["output"]["structured"]["name"],"made-by-model")
        self.assertNotIn("made-by-model",[w["name"] for w in admin.workflows()])

class Messaging(unittest.TestCase):
    def test_whatsapp_signature_queue_dedup_and_uncertain_send(self):
        secret="S"*32;phone="111";allowed={"123"};raw=json.dumps({"object":"whatsapp_business_account","entry":[{"changes":[{"field":"messages","value":{"metadata":{"phone_number_id":phone},"messages":[{"from":"123","id":"event1","type":"text","text":{"body":"hello"}},{"from":"999","id":"event2","type":"text","text":{"body":"ignore"}}]}}]}]}).encode()
        sig="sha256="+hmac.new(secret.encode(),raw,hashlib.sha256).hexdigest()
        with self.assertRaises(PermissionError):messages(raw,"sha256=bad",secret,phone,allowed)
        result=messages(raw,sig,secret,phone,allowed);self.assertEqual(result,[("123","event1","hello")])
        with tempfile.TemporaryDirectory() as root:
            bridge=MagicMock();bridge.reply.return_value="reply";send=MagicMock(side_effect=RuntimeError("uncertain"))
            queue=Inbox(Path(root)/"inbox.db",bridge,send);queue.admit(result);queue.admit(result)
            self.assertTrue(queue.once());self.assertFalse(queue.once());self.assertEqual(queue.status(),{"attention":1});send.assert_called_once()
            restarted=Inbox(Path(root)/"inbox.db",bridge,send);restarted.admit(result);self.assertFalse(restarted.once())
    def test_group_boundary(self):
        c=MagicMock();c.capabilities.return_value={"scope":"registered-workflow-agent"};c.assistants.return_value=[{"name":"test","version":"1"}]
        c.chat.return_value={"thread":"t","id":"j"};c.wait.return_value={"status":"completed","tasks":[{"output":{"text":"reply"}}]}
        group=Bridge(c,":memory:","slack",{"1","2"},"test","1",group="room")
        self.addCleanup(group.db.close)
        self.assertIsNone(group.reply("1","1","hi"));self.assertIsNone(group.reply("1","1","hi",group="other"))
        self.assertEqual(slack_event(group,{"channel_type":"group","channel":"room","user":"1","ts":"1","text":"hi"}),"reply")
        self.assertEqual(slack_event(group,{"channel_type":"group","channel":"room","user":"2","ts":"2","text":"hi"}),"reply")
        self.assertEqual(c.chat.call_args.kwargs["thread"],"t")
        self.assertIsNone(slack_event(group,{"channel_type":"group","channel":"room","user":"not-allowed","ts":"3","text":"hi"}))
    def test_discord_fixture(self):
        import sys
        bridge=MagicMock();bridge.reply.return_value="answer"
        author=SimpleNamespace(bot=False,id=42);channel=SimpleNamespace(id=1,send=AsyncMock())
        msg=SimpleNamespace(author=author,guild=None,channel=channel,id=5,content="hello")
        fake=SimpleNamespace(AllowedMentions=SimpleNamespace(none=lambda:"none"))
        with patch.dict(sys.modules,{"discord":fake}):asyncio.run(discord_event(bridge,msg))
        bridge.reply.assert_called_once_with("42","5","hello",group=None);channel.send.assert_awaited_once_with("answer",allowed_mentions="none")
