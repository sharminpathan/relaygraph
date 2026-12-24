import argparse
import asyncio
import json
from dataclasses import asdict
from .demo import demo_graph
from .graph import Runner
from .store import Store
from .report import render

def main():
    parser=argparse.ArgumentParser(description="RelayGraph offline demo and trace export")
    parser.add_argument("--db",default="relaygraph.sqlite")
    sub=parser.add_subparsers(dest="command",required=True)
    demo=sub.add_parser("demo")
    demo.add_argument("--growth",type=float,default=.3)
    demo.add_argument("--incident-rate",type=float,default=.01)
    approval=sub.add_parser("decide")
    approval.add_argument("run_id")
    approval.add_argument("decision",choices=["approve","reject"])
    report=sub.add_parser("report")
    report.add_argument("run_id")
    report.add_argument("--output",default="trace.html")
    args=parser.parse_args()
    with Store(args.db) as store:
        runner=Runner(demo_graph(),store)
        if args.command=="demo":
            result=asyncio.run(runner.run({"growth":args.growth,"incident_rate":args.incident_rate}))
        elif args.command=="decide":
            result=asyncio.run(runner.resume(args.run_id,{"release":args.decision=="approve"}))
        else:
            render(store,args.run_id,args.output)
            print(args.output)
            return
        print(json.dumps(asdict(result),indent=2))
if __name__=="__main__":
    main()
