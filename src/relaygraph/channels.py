"""Private-message adapters. Explicit sender allowlist and scoped API token required."""
import argparse
import asyncio
import os
import sqlite3
import threading
from .sdk import Client, APIError

class Bridge:
    def __init__(self, client, path, channel, allowed, name, version, *, group=None):
        if not allowed or client.capabilities().get("scope")!="registered-workflow-agent":
            raise ValueError("Configure an allowlist and scoped agent token")
        if not any((x["name"],x["version"])==(name,version) for x in client.assistants()):
            raise ValueError("Assistant unavailable")
        self.client,self.channel,self.allowed=client,channel,allowed
        self.name,self.version=name,version
        self.group=group
        self.lock=threading.Lock()
        self.db=sqlite3.connect(path,check_same_thread=False)
        self.db.executescript("""CREATE TABLE IF NOT EXISTS sessions(peer TEXT PRIMARY KEY,thread TEXT);
            CREATE TABLE IF NOT EXISTS receipts(peer TEXT,event TEXT,PRIMARY KEY(peer,event));""")

    def reply(self,user,event,text,*,group=None):
        if group!=self.group or user not in self.allowed or not text or not text.strip(): return None
        peer=":".join([self.channel,("group:"+group) if group else user,self.name,self.version])
        with self.lock:
            if self.db.execute("SELECT 1 FROM receipts WHERE peer=? AND event=?",(peer,event)).fetchone(): return None
            if text.strip()=="/new":
                with self.db:
                    self.db.execute("DELETE FROM sessions WHERE peer=?",(peer,))
                    self.db.execute("INSERT INTO receipts VALUES(?,?)",(peer,event))
                return "The next message starts a new conversation."
            row=self.db.execute("SELECT thread FROM sessions WHERE peer=?",(peer,)).fetchone()
            try:
                import hashlib
                key="channel:"+hashlib.sha256((peer+":"+user+":"+event).encode()).hexdigest()
                turn=self.client.chat(self.name,self.version,text,thread=row[0] if row else None,key=key)
                with self.db:
                    self.db.execute("INSERT OR REPLACE INTO sessions VALUES(?,?)",(peer,turn["thread"]))
                    self.db.execute("INSERT INTO receipts VALUES(?,?)",(peer,event))
                run=self.client.wait(turn["id"],poll=1,timeout=65)
                if run["status"]=="completed":
                    return run["tasks"][0]["output"]["text"][:3500] or "No text returned."
                return "Run "+run["status"]+". Check RelayGraph for details."
            except (OSError,APIError,ValueError):
                return "Unable to confirm the reply. Check run history before retrying."

def slack_event(bridge,event):
    if event.get("bot_id") or event.get("subtype"): return None
    group=event.get("channel") if event.get("channel_type")!="im" else None
    if event.get("channel_type")!="im" and not group: return None
    return bridge.reply(event.get("user"),event["ts"],event.get("text"),group=group)

async def telegram_event(bridge,update):
    msg=update.message
    if not msg or not msg.from_user or msg.from_user.is_bot: return
    group=str(getattr(msg.chat,"id","")) if msg.chat.type!="private" else None
    if msg.chat.type!="private" and not group:return
    answer=await asyncio.to_thread(bridge.reply,str(msg.from_user.id),str(update.update_id),msg.text,group=group)
    if answer: await msg.reply_text(answer)

async def discord_event(bridge,message):
    if message.author.bot:return
    group=str(message.channel.id) if message.guild is not None else None
    answer=await asyncio.to_thread(bridge.reply,str(message.author.id),str(message.id),message.content,group=group)
    if answer:
        import discord
        await message.channel.send(answer[:1900],allowed_mentions=discord.AllowedMentions.none())

def main():
    p=argparse.ArgumentParser()
    p.add_argument("channel",choices=["slack","telegram","discord","whatsapp"])
    p.add_argument("--db",default="relaygraph-channels.sqlite")
    p.add_argument("--port",type=int,default=8766)
    opts=p.parse_args()
    users={x.strip() for x in os.environ["RELAYGRAPH_SENDERS"].split(",") if x.strip()}
    bridge=Bridge(Client(),opts.db,opts.channel,users,os.environ["RELAYGRAPH_ASSISTANT"],os.environ["RELAYGRAPH_VERSION"],group=os.getenv("RELAYGRAPH_GROUP_ID") or None)
    if opts.channel=="slack":
        from slack_bolt import App
        from slack_bolt.adapter.socket_mode import SocketModeHandler
        app=App(token=os.environ["SLACK_BOT_TOKEN"])
        @app.event("message")
        def message(event,say):
            answer=slack_event(bridge,event)
            if answer: say(text=answer,mrkdwn=False,unfurl_links=False,unfurl_media=False)
        SocketModeHandler(app,os.environ["SLACK_APP_TOKEN"]).start()
    elif opts.channel=="telegram":
        from telegram.ext import Application, MessageHandler, filters
        app=Application.builder().token(os.environ["TELEGRAM_BOT_TOKEN"]).build()
        async def message(update,context): await telegram_event(bridge,update)
        app.add_handler(MessageHandler(filters.TEXT & (filters.ChatType.GROUPS if bridge.group else filters.ChatType.PRIVATE),message))
        app.run_polling()

    elif opts.channel=="discord":
        import discord
        intents=discord.Intents.default();intents.message_content=True
        bot=discord.Client(intents=intents)
        @bot.event
        async def on_message(message): await discord_event(bridge,message)
        bot.run(os.environ["DISCORD_BOT_TOKEN"])
    else:
        from .whatsapp import Inbox,server,sender
        if bridge.group: raise ValueError("WhatsApp webhook supports private chats only")
        phone=os.environ["WHATSAPP_PHONE_ID"]
        queue=Inbox(opts.db+".inbox",bridge,sender(phone,os.environ["WHATSAPP_TOKEN"],os.environ["WHATSAPP_API_VERSION"]))
        stop=threading.Event()
        srv=server(queue,os.environ["WHATSAPP_APP_SECRET"],os.environ["WHATSAPP_VERIFY_TOKEN"],phone,users,port=opts.port)
        worker=threading.Thread(target=queue.run,args=(stop,),daemon=True);worker.start()
        try:srv.serve_forever()
        except KeyboardInterrupt:pass
        finally:stop.set();srv.server_close();worker.join(timeout=5)
