"""Export completed run traces in OTLP/HTTP JSON format (operator invoked).
Only execution metadata is exported, never task inputs, outputs or error text.
"""
from __future__ import annotations
import hashlib
from .catalog import HTTP,checked_base

def _id(value,size):
    return hashlib.sha256(value.encode()).hexdigest()[:size]

def otlp_payload(db,job_id):
    run=db.job(job_id); events=db.events(job_id,limit=1000)
    trace_id=_id(job_id,32); spans=[]; claims={}
    for e in events:
        if e["event"]=="claimed": claims[(e["node"],e["detail"]["attempt"])]=e
        if e["event"]=="finished":
            attempt=e["detail"]["attempt"]; start=claims.get((e["node"],attempt),e)
            spans.append({"traceId":trace_id,"spanId":_id(f'{job_id}:{e["node"]}:{attempt}',16),
                          "name":e["node"],"kind":1,"startTimeUnixNano":str(int(start["at"]*1e9)),
                          "endTimeUnixNano":str(int(e["at"]*1e9)),
                          "attributes":[{"key":"relaygraph.state","value":{"stringValue":e["detail"]["state"]}},
                                        {"key":"relaygraph.attempt","value":{"intValue":str(attempt)}}],
                          "status":{"code":1 if e["detail"]["state"]=="done" else 2}})
    return {"resourceSpans":[{"resource":{"attributes":[{"key":"service.name","value":{"stringValue":"relaygraph"}}]},
             "scopeSpans":[{"scope":{"name":"relaygraph"},"spans":spans}]}]}

async def export(db,job_id,endpoint,headers=None,transport=None,allow_local=False):
    url=checked_base(endpoint,allow_local)
    payload=otlp_payload(db,job_id)
    await (transport or HTTP()).request("POST",url,headers or {},payload)
    return len(payload["resourceSpans"][0]["scopeSpans"][0]["spans"])
