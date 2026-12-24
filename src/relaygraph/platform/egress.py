"""Dedicated browser HTTPS CONNECT proxy: exact host allowlist and pinned public IP.

Deploy only inside a private browser network. It admits no plain HTTP requests,
does not terminate TLS, and never forwards browser-supplied proxy headers.
"""
import argparse
import os
import select
import socket
import threading
import time
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from .webresearch import check_url,host_allowlist,public_ip

def destination(target,hosts):
    if not isinstance(target,str) or not target.endswith(":443") or "/" in target or "?" in target or "#" in target:
        raise PermissionError("Only HTTPS CONNECT is supported")
    p=check_url("https://"+target,hosts)
    return p.hostname,public_ip(p.hostname)

def create_proxy(hosts,host="127.0.0.1",port=8080):
    if not hosts:raise ValueError("Browser proxy requires exact allowed hosts")
    slots=threading.BoundedSemaphore(16)
    class Handler(BaseHTTPRequestHandler):
        timeout=15
        def log_message(self,*args):pass
        def do_CONNECT(self):
            if not slots.acquire(blocking=False):self.send_error(503);return
            try:
                try: name,ip=destination(self.path,hosts)
                except (ValueError,PermissionError,OSError):self.send_error(403);return
                try: upstream=socket.create_connection((ip,443),10)
                except OSError:self.send_error(502);return
                with upstream:
                    self.close_connection=True
                    self.send_response(200,"Connection Established");self.end_headers()
                    self.wfile.flush()
                    self.connection.settimeout(10);upstream.settimeout(10)
                    deadline=time.monotonic()+120;total=0
                    while time.monotonic()<deadline and total<32_000_000:
                        ready,_,_=select.select([self.connection,upstream],[],[],min(10,max(0,deadline-time.monotonic())))
                        if not ready:continue
                        for source in ready:
                            block=source.recv(65536)
                            if not block:return
                            total+=len(block)
                            if total>32_000_000:return
                            dest=upstream if source is self.connection else self.connection
                            dest.sendall(block)
            except (OSError,TimeoutError):pass
            finally:slots.release()
        def do_GET(self):self.send_error(403)
        do_POST=do_GET;do_PUT=do_GET;do_DELETE=do_GET;do_PATCH=do_GET
    return ThreadingHTTPServer((host,port),Handler)

def main(argv=None):
    parser=argparse.ArgumentParser();parser.add_argument("--host",default="127.0.0.1");parser.add_argument("--port",type=int,default=8080)
    args=parser.parse_args(argv)
    server=create_proxy(host_allowlist(os.getenv("RELAYGRAPH_BROWSER_HOSTS","")),args.host,args.port)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()

if __name__=="__main__":main()
