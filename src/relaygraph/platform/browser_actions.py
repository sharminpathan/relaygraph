"""Reviewed browser action lists using an operator-provisioned isolated CDP browser.

An application route filter is defense in depth, NOT a network sandbox.
The operator must provide a dedicated browser with enforced HTTPS egress policy.
No local browser fallback, arbitrary JS, persisted sessions or credential injection.
"""
from __future__ import annotations
import os
from .webresearch import check_url,host_allowlist
from .artifacts import file_record

class Browser:
    def __init__(self,endpoint=None,hosts=None,egress=None):
        self.endpoint=endpoint or os.getenv("RELAYGRAPH_BROWSER_CDP")
        self.hosts=host_allowlist(os.getenv("RELAYGRAPH_BROWSER_HOSTS","")) if hosts is None else frozenset(hosts)
        self.egress=(os.getenv("RELAYGRAPH_BROWSER_EGRESS_ENFORCED")=="1") if egress is None else egress
    @property
    def enabled(self): return bool(self.endpoint and self.hosts and self.egress)
    def validate(self,cfg):
        if not self.enabled: raise PermissionError("Dedicated browser and enforced egress are required")
        if set(cfg)-{"actions"}: raise ValueError("Unknown browser settings")
        actions=cfg["actions"]
        if not isinstance(actions,list) or not 1<=len(actions)<=20 or not isinstance(actions[0],dict) or actions[0].get("op")!="goto": raise ValueError("Start with a navigation and use 1-20 actions")
        for a in actions:
            if not isinstance(a,dict): raise ValueError("Invalid browser action")
            op=a.get("op")
            keys={"goto":{"op","url"},"click":{"op","selector"},"fill":{"op","selector","text"},
                "read":{"op","selector"},"screenshot":{"op","name"}}
            if op not in keys or set(a)!=keys[op]: raise ValueError("Unsupported browser action")
            if op=="goto": check_url(a["url"],self.hosts)
            if "selector" in a and (not isinstance(a["selector"],str) or not 1<=len(a["selector"])<=300): raise ValueError("Invalid selector")
            if "text" in a and (not isinstance(a["text"],str) or len(a["text"])>4000): raise ValueError("Invalid text")
            if op=="screenshot": file_record(a["name"],b"")
        return actions
    async def execute(self,cfg):
        actions=self.validate(cfg)
        try: from playwright.async_api import async_playwright
        except ImportError: raise PermissionError("Install relaygraph[browser]") from None
        async with async_playwright() as p:
            browser=await p.chromium.connect_over_cdp(self.endpoint,timeout=10000)
            return await self._run(browser,actions)
    async def _run(self,browser,actions):
        # Never interact with default/existing contexts. Closing our context
        # removes its cookies, pages and local storage.
        context=await browser.new_context(accept_downloads=False,service_workers="block",viewport={"width":1280,"height":800})
        try:
            async def route(r):
                try: check_url(r.request.url,self.hosts)
                except (ValueError,PermissionError): await r.abort();return
                await r.continue_()
            await context.route("**/*",route)
            if not hasattr(context,"route_web_socket"): raise PermissionError("Browser requires WebSocket interception")
            async def close_socket(ws): await ws.close()
            await context.route_web_socket("**/*",close_socket)
            page=await context.new_page();page.set_default_timeout(8000)
            reads=[];artifacts=[];total=0
            for a in actions:
                op=a["op"]
                if op=="goto":
                    await page.goto(a["url"],wait_until="domcontentloaded",timeout=12000)
                elif op=="click": await page.locator(a["selector"]).click()
                elif op=="fill": await page.locator(a["selector"]).fill(a["text"])
                elif op=="read":
                    reads.append({"url":page.url,"text":(await page.locator(a["selector"]).inner_text())[:20000]})
                elif op=="screenshot":
                    raw=await page.screenshot(type="png",timeout=8000)
                    total+=len(raw)
                    if total>1_000_000: raise ValueError("Screenshot size limit")
                    artifacts.append(file_record(a["name"],raw))
                check_url(page.url,self.hosts)
            return {"url":page.url,"reads":reads,"artifacts":artifacts}
        finally: await context.close()
