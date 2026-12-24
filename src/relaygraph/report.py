"""Portable, escaped, offline HTML run inspection; no external scripts."""
from html import escape
from pathlib import Path
from .store import encode

def render(store, run_id, path):
    _,s,_=store.load(run_id)
    events=store.events(run_id)
    labels={"done":"Complete","waiting":"Waiting","skipped":"Skipped","failed":"Failed"}
    nodes="".join(f'<div class="node"><span class="{escape(v)}">{escape(labels.get(v,v))}</span>'
                  f'<h3>{escape(k)}</h3><pre>{escape(encode(s["outputs"].get(k,s["errors"].get(k,""))))}</pre></div>'
                  for k,v in s["nodes"].items())
    rows="".join(f'<tr><td>{e["seq"]}</td><td>{escape(e["type"])}</td>'
                 f'<td>{escape(e.get("node",""))}</td><td>{escape(encode({k:v for k,v in e.items() if k not in ("seq","at","type","node")}))}</td></tr>'
                 for e in events)
    html=f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>RelayGraph run</title><style>
*{{box-sizing:border-box}} body{{background:#f5f5f1;color:#182d28;font:15px system-ui;margin:0;padding:32px}}
main{{max-width:1080px;margin:auto}} h1{{font-size:44px;letter-spacing:-2px;margin-bottom:4px}} h2{{margin-top:32px}}
small{{color:#526960}} .grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px}}
.node{{background:white;border:1px solid #cdd9d1;padding:18px;border-radius:16px;min-width:0}}
.node span{{font-size:12px;border-radius:32px;background:#e8eae5;padding:5px 9px}} .node .done{{background:#d6f2df}} .node .failed{{background:#ffdcd7}}
pre{{font:13px ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere}}table{{width:100%;border-collapse:collapse;background:white}}
th,td{{text-align:left;padding:12px;border-bottom:1px solid #dce1d9;overflow-wrap:anywhere}} td:last-child{{font:12px monospace}}
.wrap{{overflow:auto}} .status{{font-size:24px;font-weight:bold}} code{{overflow-wrap:anywhere}}
</style><main><small>RelayGraph / Run inspection</small><h1>Execution trace</h1>
<p class="status">{escape(s["status"].capitalize())}</p><small>Run <code>{escape(run_id)}</code> · {len(events)} events</small>
<h2>Nodes</h2><div class="grid">{nodes}</div><h2>Pending approvals</h2><pre>{escape(encode(s["pending"]))}</pre>
<h2>Event log</h2><div class="wrap"><table><thead><tr><th>#</th><th>Event</th><th>Node</th><th>Details</th></tr></thead><tbody>{rows}</tbody></table></div></main></html>"""
    Path(path).write_text(html,encoding="utf-8")
