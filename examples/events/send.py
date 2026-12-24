"""Send a signed event from an existing messaging bridge or CI system."""
import hashlib,hmac,json,os,time,uuid
from urllib.request import Request,urlopen
from urllib.parse import urlsplit
from relaygraph.sdk import NoRedirect
from urllib.request import build_opener
url=os.getenv("RELAYGRAPH_URL","http://127.0.0.1:8765").rstrip("/")
u=urlsplit(url)
if u.scheme!="https" and not (u.scheme=="http" and u.hostname in ("127.0.0.1","localhost","::1")):
    raise ValueError("TLS required outside loopback")
alias="incoming"
event=os.getenv("EVENT_ID",uuid.uuid4().hex)
raw=json.dumps({"message":"Hello from CI"}).encode()
stamp=str(int(time.time()))
sig=hmac.new(os.environ["RELAYGRAPH_HOOK_SECRET"].encode(),(alias+"."+stamp+"."+event+".").encode()+raw,hashlib.sha256).hexdigest()
request=Request(url+"/hooks/"+alias,data=raw,headers={"Content-Type":"application/json","X-RelayGraph-Timestamp":stamp,"X-RelayGraph-Event":event,"X-RelayGraph-Signature":"sha256="+sig})
with build_opener(NoRedirect()).open(request,timeout=10) as response:
    print(response.read().decode())
