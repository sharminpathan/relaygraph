"""Opt-in container execution. No host fallback, network, credentials or host mounts."""
from __future__ import annotations
import asyncio
import json
import os
import re
import shutil
import uuid
from .artifacts import validate_records
from .catalog import ConnectorError

# Runs entirely inside an operator-pinned Python image. The user's program receives
# input.json and writes regular files into artifacts/. The host independently
# validates every returned artifact envelope; output is never executed on the host.
HARNESS = r'''
import base64,json,os,resource,stat,subprocess,sys
from pathlib import Path
data=json.load(sys.stdin)
root=Path("/work")
(root/"artifacts").mkdir()
(root/"input.json").write_text(json.dumps(data["inputs"]))
(root/"task.py").write_text(data["code"])
def limits():
    resource.setrlimit(resource.RLIMIT_FSIZE,(1048576,1048576))
    resource.setrlimit(resource.RLIMIT_CPU,(20,20))
with open(root/"stdout","wb") as out,open(root/"stderr","wb") as err:
    proc=subprocess.run([sys.executable,"-I",str(root/"task.py")],cwd=root,stdin=subprocess.DEVNULL,
         stdout=out,stderr=err,timeout=data["timeout"],preexec_fn=limits,env={"PATH":"/usr/local/bin:/usr/bin:/bin","HOME":"/tmp","PYTHONIOENCODING":"utf-8"})
files=[];size=0
for f in sorted((root/"artifacts").iterdir()):
    if len(files)>=12: raise ValueError("Too many artifacts")
    info=f.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1: raise ValueError("Not a regular artifact")
    size+=info.st_size
    if size>1000000: raise ValueError("Artifact limit")
    fd=os.open(f,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as fh: raw=fh.read(1000001)
    if len(raw)!=info.st_size: raise ValueError("Artifact changed")
    files.append({"name":f.name,"base64":base64.b64encode(raw).decode()})
def text(p):
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f: return f.read(12000).decode(errors="replace")
print(json.dumps({"returncode":proc.returncode,"stdout":text(root/"stdout"),"stderr":text(root/"stderr"),"artifacts":files}))
'''

class Sandbox:
    def __init__(self,image=None,runtime=None):
        self.image=image or os.getenv("RELAYGRAPH_SANDBOX_IMAGE")
        self.runtime=runtime or os.getenv("RELAYGRAPH_CONTAINER_RUNTIME","docker")
    @property
    def enabled(self): return bool(self.image)
    def command(self,name):
        if not self.enabled or not re.fullmatch(r"(?:[A-Za-z0-9_./:-]+@)?sha256:[0-9a-f]{64}",self.image or ""):
            raise PermissionError("Configure a trusted digest-pinned container image")
        if self.runtime not in ("docker","podman"): raise ValueError("Unsupported container runtime")
        binary=shutil.which(self.runtime)
        if not binary: raise PermissionError("Container runtime unavailable; no host fallback")
        return [binary,"run","--rm","--name",name,"--pull=never","--network=none","--read-only",
                "--cap-drop=ALL","--security-opt=no-new-privileges","--user=65534:65534","--pids-limit=64",
                "--memory=256m","--cpus=1","--ulimit","nofile=128:128","--log-driver=none",
                "--tmpfs","/work:rw,noexec,nosuid,nodev,mode=1777,size=32m",
                "--tmpfs","/tmp:rw,noexec,nosuid,nodev,mode=1777,size=16m","--workdir=/work","-i",
                "--entrypoint=python",self.image,"-I","-c",HARNESS]
    async def execute(self,config,timeout=30):
        code=config["code"]; inputs=config.get("inputs",{})
        if not isinstance(code,str) or not 1<=len(code)<=64000 or not isinstance(inputs,dict): raise ValueError("Invalid sandbox inputs")
        timeout=min(25,max(1,int(timeout)-3))
        raw=json.dumps({"code":code,"inputs":inputs,"timeout":timeout},allow_nan=False).encode()
        if len(raw)>500000: raise ValueError("Sandbox input too large")
        name="relaygraph-"+uuid.uuid4().hex
        command=self.command(name)
        # The container gets no --env, --volume or socket. CLI inherits only
        # operator runtime environment, never user/model-derived configuration.
        proc=await asyncio.create_subprocess_exec(*command,stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL)
        async def exchange():
            proc.stdin.write(raw); await proc.stdin.drain();proc.stdin.close()
            output=bytearray()
            while True:
                block=await proc.stdout.read(65536)
                if not block: break
                output.extend(block)
                if len(output)>1_600_000: raise ValueError("Sandbox output limit")
            if await proc.wait()!=0: raise ConnectorError("Container execution failed")
            return json.loads(output)
        try:
            result=await asyncio.wait_for(exchange(),timeout+3)
            if not isinstance(result,dict) or result.get("returncode")!=0: raise ConnectorError("Program returned a failure")
            stdout=result["stdout"]; stderr=result["stderr"]
            if not isinstance(stdout,str) or not isinstance(stderr,str): raise ValueError("Invalid sandbox output")
            return {"stdout":stdout[:12000],"stderr":stderr[:12000],"artifacts":validate_records(result["artifacts"])}
        finally:
            if proc.returncode is None:
                try: proc.kill()
                except ProcessLookupError: pass
                try: await asyncio.wait_for(proc.communicate(),2)
                except TimeoutError: pass
            # The CLI may fail while the daemon still owns a live container.
            cleanup=await asyncio.create_subprocess_exec(command[0],"rm","-f",name,
                stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.DEVNULL)
            try: await asyncio.wait_for(cleanup.wait(),5)
            except TimeoutError: cleanup.kill();await cleanup.wait()
