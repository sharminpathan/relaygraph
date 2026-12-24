"""Narrow HTTPS research: exact operator allowlist, DNS pinning, no redirects or cookies."""
from __future__ import annotations
import asyncio
import http.client
import ipaddress
import os
import socket
import ssl
import time
from html.parser import HTMLParser
from urllib.parse import urlsplit,urljoin

def host_allowlist(value):
    result=set()
    for host in filter(None,(value or "").split(",")):
        host=host.strip().lower().rstrip(".")
        if not host or any(x in host for x in "/:@*?#") or "." not in host: raise ValueError("Use exact DNS names")
        try: ipaddress.ip_address(host)
        except ValueError: pass
        else: raise ValueError("Use DNS names, not IP literals")
        result.add(host)
    return frozenset(result)

def check_url(url,hosts):
    if not isinstance(url,str) or len(url)>2048 or any(ord(c)<33 or c=="\\" for c in url): raise ValueError("Invalid URL")
    p=urlsplit(url)
    if p.scheme!="https" or p.username or p.password or p.hostname not in hosts or p.port not in (None,443) or p.fragment:
        raise PermissionError("URL outside operator HTTPS allowlist")
    return p

def public_ip(host):
    # Refuse any private/mixed DNS answer; connect to the chosen validated IP,
    # with TLS certificate validation and SNI against the original hostname.
    addresses=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
    ips=[v[4][0] for v in addresses]
    if not ips or any((not (a:=ipaddress.ip_address(x)).is_global) or a.is_multicast or a.is_reserved or a.is_loopback or a.is_link_local or a.is_unspecified for x in ips): raise PermissionError("Non-public destination")
    return ips[0]

class PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self,host,ip):
        super().__init__(host,443,timeout=12,context=ssl.create_default_context())
        self.ip=ip
    def connect(self):
        sock=socket.create_connection((self.ip,443),self.timeout)
        try: self.sock=self._context.wrap_socket(sock,server_hostname=self.host)
        except BaseException: sock.close();raise

class Extract(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.skip=0;self.title=False;self.titles=[];self.text=[];self.links=[]
    def handle_starttag(self,tag,attrs):
        if tag in ("script","style","template","noscript"): self.skip+=1
        if tag=="title": self.title=True
        if tag=="a" and not self.skip and len(self.links)<80:
            link=dict(attrs).get("href")
            if link: self.links.append(link[:2000])
    def handle_endtag(self,tag):
        if tag in ("script","style","template","noscript") and self.skip:self.skip-=1
        if tag=="title": self.title=False
    def handle_data(self,data):
        if self.skip:return
        if self.title: self.titles.append(data)
        self.text.append(data)

class Research:
    def __init__(self,hosts=None): self.hosts=host_allowlist(os.getenv("RELAYGRAPH_WEB_HOSTS","")) if hosts is None else frozenset(hosts)
    def _get(self,url):
        p=check_url(url,self.hosts);ip=public_ip(p.hostname)
        conn=PinnedHTTPS(p.hostname,ip)
        try:
            conn.request("GET",(p.path or "/")+("?" + p.query if p.query else ""),headers={"Accept":"text/html,text/plain","User-Agent":"RelayGraph Research/0.5","Accept-Encoding":"identity"})
            # http.client does not follow redirects or send cookies.
            response=conn.getresponse()
            if response.status!=200: raise ValueError("Research requires a successful, non-redirect response")
            if response.getheader("Content-Encoding","identity")!="identity": raise ValueError("Unsupported content encoding")
            mime=response.getheader("Content-Type","").split(";")[0].lower()
            if mime not in ("text/html","text/plain"): raise ValueError("Unsupported research response")
            result=bytearray();deadline=time.monotonic()+15
            while True:
                if time.monotonic()>deadline: raise TimeoutError("Research response deadline")
                chunk=response.read1(min(65536,750001-len(result)))
                if not chunk:break
                result.extend(chunk)
                if len(result)>750000: raise ValueError("Research response too large")
            raw=bytes(result)
        finally: conn.close()
        content=raw.decode("utf-8",errors="replace")
        if mime=="text/plain": return {"url":url,"text":content[:50000],"title":"","links":[]}
        parser=Extract();parser.feed(content);links=[]
        for path in parser.links:
            target=urljoin(url,path)
            try:check_url(target,self.hosts)
            except (ValueError,PermissionError):continue
            if target not in links: links.append(target)
        return {"url":url,"title":" ".join(" ".join(parser.titles).split())[:500],
                "text":" ".join(" ".join(parser.text).split())[:50000],"links":links}
    async def read(self,url):
        return await asyncio.to_thread(self._get,url)
