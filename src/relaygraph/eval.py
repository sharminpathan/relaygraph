"""Repeatable task-level evaluation without judge-model dependencies."""
from dataclasses import dataclass
from typing import Callable
import time

@dataclass(frozen=True)
class Case:
    name:str
    input:object
    check:Callable

async def evaluate(run,cases):
    rows=[]
    for case in cases:
        start=time.perf_counter()
        try:
            output=await run(case.input)
            passed=bool(case.check(output))
            error=None
        except Exception as exc:
            passed=False
            error=f"{type(exc).__name__}: {exc}"
        rows.append(dict(name=case.name,passed=passed,error=error,
                         elapsed_ms=round((time.perf_counter()-start)*1000,3)))
    return {"cases":rows,"pass_rate":sum(x["passed"] for x in rows)/len(rows) if rows else None}
