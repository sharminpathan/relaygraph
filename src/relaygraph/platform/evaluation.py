"""Offline regression suite with explicit assertions and run-to-run comparison."""
from __future__ import annotations
import asyncio
import time
from .spec import Workflow, predicate
from .engine import Worker
from .db import TERMINAL

async def run_suite(execution,workflow,cases,timeout=60,approve=False):
    rows=[]
    for case in cases:
        start=time.perf_counter()
        job=execution.submit(workflow,case.get("inputs",{}))
        worker=Worker(execution)
        deadline=time.monotonic()+timeout
        status=None
        while time.monotonic()<deadline:
            await worker.once()
            run=execution.db.job(job); status=run["status"]
            if status in TERMINAL or status=="paused": break
            await asyncio.sleep(.02)
        outputs={x["node"]:x["output"] for x in run["tasks"] if x["state"]=="done"}
        checks=[]
        for assertion in case.get("checks",[]):
            try: passed=predicate(assertion,{"inputs":case.get("inputs",{}),"outputs":outputs})
            except (ValueError,KeyError,TypeError): passed=False
            checks.append(passed)
        rows.append({"name":case["name"],"run_id":job,"status":status,"checks":checks,
                     "passed":status=="completed" and all(checks),"elapsed_ms":round((time.perf_counter()-start)*1000,3)})
    return {"cases":rows,"pass_rate":sum(r["passed"] for r in rows)/len(rows) if rows else None}
