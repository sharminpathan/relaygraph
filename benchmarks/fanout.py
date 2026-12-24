"""Compare identical simulated I/O tasks at different concurrency levels."""
import asyncio
import json
import statistics
import time
from relaygraph import Graph, Node, Runner, Store

async def task(c):
    await asyncio.sleep(.02)
    return 1
async def measure(concurrency):
    times=[]
    for _ in range(5):
        with Store() as store:
            graph=Graph(*(Node(f"task_{i}",task) for i in range(16)))
            start=time.perf_counter()
            r=await Runner(graph,store,concurrency).run({})
            times.append(time.perf_counter()-start)
            assert len(r.outputs)==16
    return round(statistics.median(times)*1000,2)
async def main():
    print(json.dumps({"workload":"16 synthetic 20ms async sleeps; median of 5",
                      "sequential_ms":await measure(1),"parallel_8_ms":await measure(8)},indent=2))
if __name__=="__main__":
    asyncio.run(main())
