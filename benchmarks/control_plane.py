"""Synthetic durable task throughput: same local 20-ms async workload, different worker counts."""
import asyncio
import json
import statistics
import tempfile
import time
from pathlib import Path
from relaygraph.platform import Database,Execution,Workflow,Worker

class IOExecution(Execution):
    async def execute(self,claim):
        await asyncio.sleep(.02)
        return await super().execute(claim)

async def measure(count):
    samples=[]
    for _ in range(3):
        with tempfile.TemporaryDirectory() as directory:
            e=IOExecution(Database(Path(directory)/"queue.sqlite"))
            w=Workflow.parse({"name":"bench","version":"1","nodes":[
                {"id":f"task_{i}","kind":"value","config":{"value":i}} for i in range(32)]})
            j=e.submit(w,{})
            start=time.perf_counter()
            async def drain():
                worker=Worker(e)
                while await worker.once():pass
            await asyncio.gather(*(drain() for _ in range(count)))
            assert e.db.job(j)["status"]=="completed"
            samples.append(1000*(time.perf_counter()-start))
    return round(statistics.median(samples),2)

async def main():
    print(json.dumps({"workload":"32 synthetic 20ms async tasks; median of 3",
                      "one_worker_ms":await measure(1),"eight_workers_ms":await measure(8)},indent=2))
if __name__=="__main__":asyncio.run(main())
