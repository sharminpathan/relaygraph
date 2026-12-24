"""Optional real-browser smoke test: RELAYGRAPH_BROWSER_TEST=1 and Chromium installed."""
import os
import tempfile
import threading
import asyncio
import unittest
from pathlib import Path
from relaygraph.platform import Database,Execution,Worker
from relaygraph.platform.server import create_server

@unittest.skipUnless(os.environ.get("RELAYGRAPH_BROWSER_TEST")=="1","Optional Chromium smoke")
class Browser(unittest.TestCase):
    def test_studio_workflow(self):
        from playwright.sync_api import sync_playwright
        with tempfile.TemporaryDirectory() as directory:
            engine=Execution(Database(Path(directory)/"ui.sqlite"))
            token="fixture-local-token-12345"
            from relaygraph.platform.gateway import AgentAccess
            from relaygraph.agent import Reply
            class Fake:
                async def complete(self,messages,tools): return Reply("Model fixture replied")
            engine.model_factory=lambda cfg:Fake()
            scoped_token="scoped-test-"+"x"*32
            server=create_server(engine,token,port=0,agents=[AgentAccess(scoped_token,frozenset({("MyWriter","1")}),"agent:writer")])
            t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
            stop=threading.Event()
            worker=threading.Thread(target=lambda:asyncio.run(Worker(engine).run(stop)),daemon=True);worker.start()
            try:
                with sync_playwright() as p:
                    browser=p.chromium.launch(executable_path=os.environ.get("CHROMIUM_BIN") or None,args=["--no-sandbox"])
                    page=browser.new_page(viewport={"width":1440,"height":900})
                    errors=[]
                    page.on("pageerror",lambda error:errors.append(str(error)))
                    page.goto(f"http://127.0.0.1:{server.server_port}")
                    page.get_by_label("Access token").fill(token)
                    page.get_by_role("button",name="Connect",exact=True).click()
                    page.get_by_text("Try example notes").click()
                    page.get_by_role("button",name="Send",exact=True).click()
                    page.locator(".bubble:not(.user)").filter(has_text="Action items").wait_for(timeout=8000)
                    page.reload()
                    page.get_by_label("Access token").fill(token)
                    page.get_by_role("button",name="Connect",exact=True).click()
                    page.locator(".thread").first.click()
                    page.locator(".bubble:not(.user)").filter(has_text="Action items").wait_for(timeout=8000)
                    page.set_viewport_size({"width":390,"height":844})
                    self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                    page.get_by_role("button",name="Tasks",exact=True).click()
                    page.locator("#taskcards article").filter(has_text="evidence-pipeline").get_by_text("Open task").click()
                    page.get_by_role("button",name="Run task",exact=True).click()
                    page.locator("#job-detail .pill.completed").first.wait_for(timeout=10000)
                    page.set_viewport_size({"width":1440,"height":900})
                    page.get_by_role("button",name="Workflow studio",exact=True).click()
                    page.get_by_role("button",name="Run workflow",exact=True).wait_for()
                    assert page.get_by_text("demand",exact=True).is_visible()
                    page.get_by_role("button",name="Run workflow",exact=True).click()
                    page.get_by_role("button",name="Approve",exact=True).wait_for(timeout=15000)
                    page.get_by_role("button",name="Approve",exact=True).click()
                    page.get_by_text("completed",exact=True).first.wait_for(timeout=15000)
                    page.get_by_role("button",name="Integrations",exact=True).click()
                    page.get_by_label("Search integrations").fill("github")
                    page.get_by_text("github.issues",exact=False).first.wait_for()
                    page.get_by_role("button",name="Workflow studio",exact=True).click()
                    page.get_by_role("button",name="+ Add node",exact=True).click()
                    page.get_by_label("Node ID").fill("new_step")
                    page.get_by_label("Node ID").press("Tab")
                    page.get_by_text("new_step",exact=True).first.wait_for()
                    if os.environ.get("RELAYGRAPH_SCREENSHOT"):page.screenshot(path=os.environ["RELAYGRAPH_SCREENSHOT"],full_page=True)
                    page.get_by_role("button",name="Assistant",exact=True).click()
                    page.get_by_role("button",name="Create agent").click()
                    page.get_by_label("Agent name").fill("MyWriter")
                    page.get_by_label("Model ID").fill("fixture")
                    page.get_by_role("button",name="Save agent").click()
                    page.locator("#botform").wait_for(state="hidden")
                    page.locator("#bot option",has_text="MyWriter").wait_for(state="attached")
                    page.reload()
                    page.get_by_label("Access token").fill(scoped_token)
                    page.get_by_role("button",name="Connect",exact=True).click()
                    page.locator("#bot option",has_text="MyWriter").wait_for(state="attached")
                    self.assertFalse(page.locator("#createbot").is_visible())
                    page.get_by_label("Message",exact=True).fill("hello")
                    page.get_by_role("button",name="Send",exact=True).click()
                    page.locator(".bubble").filter(has_text="Model fixture replied").wait_for(timeout=8000)
                    page.get_by_role("button",name="View run").click()
                    page.locator("#job-detail .pill.completed").first.wait_for(timeout=8000)
                    self.assertEqual(errors,[])
                    browser.close()
            finally:
                stop.set();worker.join(3);server.shutdown();server.server_close();t.join(3)

    def test_personal_features(self):
        from playwright.sync_api import sync_playwright
        with tempfile.TemporaryDirectory() as directory:
            engine=Execution(Database(Path(directory)/"ui.sqlite"))
            token="fixture-local-token-12345"
            server=create_server(engine,token,port=0)
            t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
            stop=threading.Event()
            worker=threading.Thread(target=lambda:asyncio.run(Worker(engine).run(stop)),daemon=True);worker.start()
            try:
                with sync_playwright() as p:
                    browser=p.chromium.launch(executable_path=os.environ.get("CHROMIUM_BIN") or None,args=["--no-sandbox"])
                    page=browser.new_page(viewport={"width":1440,"height":900})
                    errors=[];page.on("pageerror",lambda error:errors.append(str(error)))
                    page.goto(f"http://127.0.0.1:{server.server_port}")
                    page.get_by_label("Access token").fill(token);page.get_by_role("button",name="Connect",exact=True).click()
                    page.get_by_role("button",name="Memory",exact=True).click()
                    page.get_by_label("Key",exact=True).fill("Preference tone");page.get_by_label("Value",exact=True).fill("Concise")
                    page.get_by_role("button",name="Remember",exact=True).click();page.get_by_text("Concise",exact=True).wait_for()
                    page.get_by_role("button",name="Forget",exact=True).click();page.get_by_text("No memories saved.").wait_for()
                    page.get_by_role("button",name="Goals",exact=True).click()
                    page.get_by_label("Title",exact=True).fill("Review tomorrow")
                    page.get_by_label("Objective",exact=True).fill("Organize notes")
                    page.locator("#goal-workflow option",has_text="notes-organizer").wait_for(state="attached")
                    page.locator("#goal-inputs input").first.fill("TODO: release")
                    page.get_by_role("button",name="Add step",exact=True).click()
                    page.get_by_role("button",name="Save draft",exact=True).click()
                    page.locator("#goal-list .pill.draft").wait_for()
                    page.get_by_role("button",name="Activate",exact=True).click()
                    for _ in range(12):
                        page.get_by_role("button",name="Refresh",exact=True).click()
                        if page.locator("#goal-list .pill.completed").count():break
                        page.wait_for_timeout(500)
                    page.locator("#goal-list .pill.completed").wait_for()
                    page.get_by_role("button",name="Tasks",exact=True).click()
                    page.locator("#taskcards article").filter(has_text="report-artifact").get_by_text("Open task").click()
                    page.get_by_role("button",name="Run task",exact=True).click()
                    page.get_by_role("button",name="Download report.md").wait_for(timeout=12000)
                    with page.expect_download() as dl:page.get_by_role("button",name="Download report.md").click()
                    self.assertEqual(dl.value.suggested_filename,"report.md")
                    page.get_by_role("button",name="Skills",exact=True).click()
                    page.get_by_text("No installed skills match.").wait_for()
                    page.set_viewport_size({"width":390,"height":844})
                    self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                    self.assertEqual(errors,[])
                    browser.close()
            finally:
                stop.set();worker.join(3);server.shutdown();server.server_close();t.join(3)

    def test_reviewed_browser_actions_fixture(self):
        from playwright.async_api import async_playwright
        from relaygraph.platform.browser_actions import Browser as RuntimeBrowser
        async def run():
            async with async_playwright() as p:
                browser=await p.chromium.launch(executable_path=os.environ.get("CHROMIUM_BIN") or None,args=["--no-sandbox"])
                # Use genuine Chromium pages and action execution, with network
                # replaced by a controlled HTML fixture. The app route policy
                # still sees the original HTTPS URL and enforces the allowlist.
                class ContextWrapper:
                    def __init__(self,ctx):self.ctx=ctx
                    def __getattr__(self,key):return getattr(self.ctx,key)
                    async def route(self,pattern,handler):
                        async def intercept(real):
                            class Route:
                                request=real.request
                                async def abort(self):await real.abort()
                                async def continue_(self):
                                    await real.fulfill(status=200,content_type="text/html",body="<main><input id='name'><button onclick=\"document.querySelector('p').textContent=document.querySelector('input').value\">Update</button><p></p></main>")
                            await handler(Route())
                        await self.ctx.route(pattern,intercept)
                class Wrapper:
                    async def new_context(self,**kw):return ContextWrapper(await browser.new_context(**kw))
                try:
                    engine=RuntimeBrowser(endpoint="http://configured-cdp",hosts={"example.com"},egress=True)
                    actions=engine.validate({"actions":[{"op":"goto","url":"https://example.com"},{"op":"fill","selector":"#name","text":"fixture"},{"op":"click","selector":"button"},{"op":"read","selector":"p"},{"op":"screenshot","name":"page.png"}]})
                    result=await engine._run(Wrapper(),actions)
                    self.assertEqual(result["reads"][0]["text"],"fixture")
                    self.assertEqual(result["artifacts"][0]["mime"],"image/png")
                finally: await browser.close()
        asyncio.run(run())
