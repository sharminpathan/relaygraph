"""Opt-in actual Linux container test; never substitutes host subprocess execution."""
import asyncio
import base64
import os
import unittest
from relaygraph.platform.sandbox import Sandbox

@unittest.skipUnless(os.environ.get("RELAYGRAPH_SANDBOX_TEST_IMAGE"),"Requires a locally loaded digest-pinned Python image")
class SandboxLive(unittest.TestCase):
    def test_container_artifacts_no_secrets_or_network(self):
        sandbox=Sandbox(os.environ["RELAYGRAPH_SANDBOX_TEST_IMAGE"])
        code="""import os,json,socket
from pathlib import Path
assert os.environ.get("RELAYGRAPH_TEST_SECRET") is None
try:
    sock=socket.create_connection(("1.1.1.1",443),timeout=1)
except OSError:
    pass
else:
    sock.close()
    raise RuntimeError("Container unexpectedly has network access")
Path("artifacts/result.json").write_text(json.dumps(json.load(open("input.json"))))
print("isolated")
"""
        os.environ["RELAYGRAPH_TEST_SECRET"]="not-for-container"
        try:
            result=asyncio.run(sandbox.execute({"code":code,"inputs":{"answer":42}},timeout=30))
        finally:os.environ.pop("RELAYGRAPH_TEST_SECRET",None)
        self.assertIn("isolated",result["stdout"])
        self.assertEqual(base64.b64decode(result["artifacts"][0]["base64"]),b'{"answer": 42}')
