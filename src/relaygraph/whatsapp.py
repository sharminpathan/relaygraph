"""WhatsApp Cloud API webhook and durable, fail-closed reply dispatch.

The operator configures a dedicated bot, phone number ID and sender allowlist.
Inbound events are authenticated with the app secret. Uncertain outbound effects
are left for operator inspection rather than replayed.
"""
from __future__ import annotations
import hmac
import hashlib
import json
import re
import sqlite3
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs
from .platform.catalog import NoRedirect

def messages(raw,signature,secret,phone_id,allowed):
    expected="sha256="+hmac.new(secret.encode(),raw,hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature,expected): raise PermissionError("Invalid webhook signature")
    data=json.loads(raw);result=[]
    if data.get("object")!="whatsapp_business_account": return result
    for e in data.get("entry",[]):
        for c in e.get("changes",[]):
            v=c.get("value",{})
            if c.get("field")!="messages" or str(v.get("metadata",{}).get("phone_number_id"))!=phone_id:continue
            for m in v.get("messages",[]):
                sender=m.get("from"); event=m.get("id"); text=m.get("text",{}).get("body")
                if sender in allowed and m.get("type")=="text" and isinstance(event,str) and 1<=len(event)<=512 and isinstance(text,str) and 1<=len(text)<=16000:
                    result.append((sender,event,text))
    return result

class Inbox:
    def __init__(self,path,bridge,sender):
        if str(path)==":memory:": raise ValueError("Durable WhatsApp queue path required")
        self.path=str(path);self.bridge,self.send=bridge,sender
        with sqlite3.connect(self.path) as c:
            c.execute("""CREATE TABLE IF NOT EXISTS whatsapp_inbox(event TEXT PRIMARY KEY,sender TEXT,text TEXT,state TEXT)""")
            # Single consumer per queue. A crash may have already sent a reply.
            c.execute("UPDATE whatsapp_inbox SET state='attention' WHERE state='processing'")
    def admit(self,items):
        with sqlite3.connect(self.path,timeout=15) as c:
            c.executemany("INSERT OR IGNORE INTO whatsapp_inbox VALUES(?,?,?,'queued')",[(ident,user,text) for user,ident,text in items])
    def once(self):
        with sqlite3.connect(self.path,timeout=15) as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT event,sender,text FROM whatsapp_inbox WHERE state='queued' ORDER BY rowid LIMIT 1").fetchone()
            if not row:return False
            c.execute("UPDATE whatsapp_inbox SET state='processing' WHERE event=?",(row[0],))
        event,user,text=row
        try:
            answer=self.bridge.reply(user,hashlib.sha256(event.encode()).hexdigest(),text)
            if answer is None: state="attention"
            else: self.send(user,answer);state="sent"
        except Exception: state="attention"
        with sqlite3.connect(self.path,timeout=15) as c:c.execute("UPDATE whatsapp_inbox SET state=? WHERE event=?",(state,event))
        return True
    def run(self,stop):
        while not stop.is_set():
            if not self.once():stop.wait(.5)
    def status(self):
        with sqlite3.connect(self.path) as c:return dict(c.execute("SELECT state,count(*) FROM whatsapp_inbox GROUP BY state"))

def sender(phone_id,token,version):
    if not re.fullmatch(r"[0-9]+",phone_id) or not re.fullmatch(r"v[0-9]+\.[0-9]+",version) or not token:raise ValueError("Invalid WhatsApp configuration")
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    def send(user,text):
        body={"messaging_product":"whatsapp","to":user,"type":"text","text":{"body":text[:3500],"preview_url":False}}
        req=urllib.request.Request(f"https://graph.facebook.com/{version}/{phone_id}/messages",method="POST",
            data=json.dumps(body).encode(),headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
        with opener.open(req,timeout=20) as r:
            data=json.loads(r.read(65536))
            if not data.get("messages"):raise RuntimeError("Message delivery not confirmed")
    return send

def server(inbox,app_secret,verify_token,phone_id,allowed,host="127.0.0.1",port=8766):
    if len(app_secret)<16 or len(verify_token)<16 or not allowed: raise ValueError("Strong webhook credentials and sender allowlist required")
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup();self.connection.settimeout(15)
        def log_message(self,*args):pass
        def answer(self,status,body=b""):
            self.send_response(status);self.send_header("Content-Type","text/plain");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
        def do_GET(self):
            p=urlsplit(self.path);q=parse_qs(p.query)
            if p.path=="/whatsapp" and q.get("hub.mode")==["subscribe"] and hmac.compare_digest(q.get("hub.verify_token",[""])[0],verify_token):
                self.answer(200,q.get("hub.challenge",[""])[0].encode())
            else:self.answer(403)
        def do_POST(self):
            if urlsplit(self.path).path!="/whatsapp":self.answer(404);return
            try:
                size=int(self.headers.get("Content-Length","0"))
                if not 0<size<=500000:raise ValueError()
                items=messages(self.rfile.read(size),self.headers.get("X-Hub-Signature-256",""),app_secret,phone_id,allowed)
                inbox.admit(items)
            except PermissionError:self.answer(403);return
            except (ValueError,TypeError,AttributeError,KeyError):self.answer(400);return
            except sqlite3.Error:self.answer(503);return
            self.answer(200,b"OK")
    return ThreadingHTTPServer((host,port),Handler)
