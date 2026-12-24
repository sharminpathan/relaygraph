"""Optional SDK integrations registered only by a trusted operator.

These adapters are intentionally not active by default. External SDKs use their
own authentication and networking; the operator supplies least-privilege credentials.
"""
from __future__ import annotations
import os
import importlib
from .frameworks import FrameworkRegistry

def postgres(inputs):
    import psycopg
    query=inputs["query"]
    with psycopg.connect(os.environ["POSTGRES_DSN"],connect_timeout=10) as conn:
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute("SET LOCAL statement_timeout = '30s'")
            cur.execute(query,inputs.get("parameters",[]))
            if cur.description is None: raise ValueError("Expected rows")
            columns=[x.name for x in cur.description]
            rows=cur.fetchmany(min(inputs.get("limit",100),1000))
            return {"columns":columns,"rows":[[str(v) if v is not None else None for v in r] for r in rows]}

def redis_get(inputs):
    import redis
    with redis.Redis.from_url(os.environ["REDIS_URL"],decode_responses=True,socket_timeout=10) as client:
        return {"value":client.get(inputs["key"])}

def neo4j_read(inputs):
    from neo4j import GraphDatabase, READ_ACCESS
    with GraphDatabase.driver(os.environ["NEO4J_URI"],auth=(os.environ["NEO4J_USER"],os.environ["NEO4J_PASSWORD"])) as driver:
        with driver.session(default_access_mode=READ_ACCESS) as session:
            result=session.run(inputs["query"],inputs.get("parameters",{}))
            rows=[]
            for record in result:
                if len(rows)>=min(inputs.get("limit",100),1000): break
                # SDK values can include custom graph and temporal objects.
                rows.append({k:str(v) if v is not None else None for k,v in record.items()})
            return rows

def s3_list(inputs):
    import boto3
    client=boto3.client("s3")
    result=client.list_objects_v2(Bucket=inputs["bucket"],Prefix=inputs.get("prefix",""),MaxKeys=min(inputs.get("limit",100),1000))
    return [{"key":x["Key"],"bytes":x["Size"]} for x in result.get("Contents",[])]

def s3_get(inputs):
    import boto3
    result=boto3.client("s3").get_object(Bucket=inputs["bucket"],Key=inputs["key"])
    with result["Body"] as body:
        raw=body.read(1_000_001)
    if len(raw)>1_000_000: raise ValueError("Object too large")
    return {"text":raw.decode("utf-8")}

def chroma_query(inputs):
    import chromadb
    client=chromadb.HttpClient(host=os.environ["CHROMA_HOST"],port=int(os.environ.get("CHROMA_PORT","8000")),
                              ssl=os.environ.get("CHROMA_SSL","true").lower()=="true")
    collection=client.get_collection(inputs["collection"])
    return collection.query(query_embeddings=[inputs["embedding"]],n_results=min(inputs.get("limit",10),100))

async def telegram_send(inputs):
    from telegram import Bot
    async with Bot(token=os.environ["TELEGRAM_BOT_TOKEN"]) as bot:
        response=await bot.send_message(chat_id=inputs["chat_id"],text=inputs["text"])
        return {"message_id":response.message_id}

async def temporal_workflow(inputs):
    from temporalio.client import Client
    client=await Client.connect(os.environ["TEMPORAL_ADDRESS"],namespace=os.environ.get("TEMPORAL_NAMESPACE","default"))
    result=await client.execute_workflow(inputs["workflow"],inputs.get("argument"),id=inputs["id"],task_queue=os.environ["TEMPORAL_TASK_QUEUE"])
    return result

def sdk_registry(names):
    registry=FrameworkRegistry()
    entries={"postgres.query":(postgres,"write"),"redis.get":(redis_get,"read"),
             "neo4j.query":(neo4j_read,"write"),"aws.s3_list":(s3_list,"read"),
             "aws.s3_get":(s3_get,"read"),"chroma.query":(chroma_query,"read"),
             "telegram.send":(telegram_send,"write"),"temporal.execute":(temporal_workflow,"write")}
    # Treat arbitrary database query text conservatively, even in read-access sessions.
    for name in names:
        if name not in entries: raise ValueError("Unknown SDK adapter")
        registry.register(name,*entries[name])
    return registry
