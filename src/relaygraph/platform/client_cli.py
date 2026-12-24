import argparse
import json
from pathlib import Path
from ..sdk import Client

def main(argv=None):
    p=argparse.ArgumentParser(prog="relaygraph-client")
    sub=p.add_subparsers(dest="command",required=True)
    for name in ("capabilities","workflows","catalog","jobs","templates","assistants","chats","goals","memories","skills"): sub.add_parser(name)
    init=sub.add_parser("init"); init.add_argument("--template",default="evidence-pipeline")
    chat=sub.add_parser("chat")
    chat.add_argument("name"); chat.add_argument("version"); chat.add_argument("message")
    chat.add_argument("--thread"); chat.add_argument("--key")
    reg=sub.add_parser("register"); reg.add_argument("file")
    submit=sub.add_parser("submit"); submit.add_argument("name"); submit.add_argument("version"); submit.add_argument("--inputs",default="{}"); submit.add_argument("--key")
    for name in ("run","wait","events","cancel"):
        cmd=sub.add_parser(name); cmd.add_argument("id")
    for name in ("create-goal","install-skill"): sub.add_parser(name).add_argument("file")
    goal=sub.add_parser("goal-action");goal.add_argument("id");goal.add_argument("action",choices=["activate","pause","resume","cancel"])
    rem=sub.add_parser("remember");rem.add_argument("key");rem.add_argument("value")
    sub.add_parser("forget").add_argument("key")
    args=p.parse_args(argv); c=Client()
    if args.command=="init":
        t=c.templates()[args.template]; c.register(t["workflow"]); result={"id":c.submit(t["workflow"]["name"],t["workflow"]["version"],t["inputs"])}
    elif args.command=="chat":
        result=c.chat(args.name,args.version,args.message,thread=args.thread,key=args.key)
        run=c.wait(result["id"],poll=1)
        result.update(status=run["status"],reply=run["tasks"][0]["output"])
    elif args.command in ("create-goal","install-skill"): result=getattr(c,args.command.replace("-","_"))(json.loads(Path(args.file).read_text()))
    elif args.command=="goal-action": result=c.goal_action(args.id,args.action)
    elif args.command=="remember": result=c.remember(args.key,args.value)
    elif args.command=="forget": result=c.forget(args.key)
    elif args.command=="register": result=c.register(json.loads(Path(args.file).read_text()))
    elif args.command=="submit": result={"id":c.submit(args.name,args.version,json.loads(args.inputs),key=args.key)}
    elif args.command in ("run","wait","events","cancel"): result=getattr(c,args.command)(args.id)
    else: result=getattr(c,args.command)()
    print(json.dumps(result,indent=2))

if __name__=="__main__": main()
