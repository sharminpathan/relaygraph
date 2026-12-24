"""Portable, bounded artifact envelopes; clients download rather than execute."""
import base64
import csv
import hashlib
import io
import re
from ..store import encode

TYPES={".txt":"text/plain",".md":"text/markdown",".csv":"text/csv",".json":"application/json",
       ".html":"text/html",".png":"image/png",".pdf":"application/pdf",".zip":"application/zip",
       ".docx":"application/vnd.openxmlformats-officedocument.wordprocessingml.document",
       ".xlsx":"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
       ".pptx":"application/vnd.openxmlformats-officedocument.presentationml.presentation"}
MAX_TOTAL=1_000_000

def file_record(name,raw):
    if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}",name) or ".." in name:
        raise ValueError("Use a simple artifact filename")
    ext="."+name.rsplit(".",1)[-1].lower()
    if ext not in TYPES or not isinstance(raw,bytes) or len(raw)>MAX_TOTAL: raise ValueError("Unsupported or oversized artifact")
    return {"name":name,"mime":TYPES[ext],"size":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),
            "base64":base64.b64encode(raw).decode("ascii")}

def validate_records(records):
    if not isinstance(records,list) or len(records)>12: raise ValueError("Too many artifacts")
    count=0; names=set(); result=[]
    for r in records:
        if not isinstance(r,dict) or not isinstance(r.get("base64"),str) or len(r["base64"])>1_400_000: raise ValueError("Invalid artifact")
        raw=base64.b64decode(r["base64"],validate=True); count+=len(raw)
        rec=file_record(r["name"],raw)
        if count>MAX_TOTAL or rec["name"] in names: raise ValueError("Artifact size or name limit")
        names.add(rec["name"]);result.append(rec)
    return result

def _csv_cell(x):
    if x is None: return ""
    if type(x) in (bool,int,float): return x
    if not isinstance(x,str): raise ValueError("CSV cells must be scalar")
    # Prevent formula execution when opened by spreadsheet apps.
    return "'"+x if x.lstrip().startswith(("=","+","-","@")) or x.startswith(("\t","\r","\n")) else x

def make(cfg):
    name=cfg["name"]; fmt=cfg["format"]; content=cfg["content"]
    if not isinstance(name,str) or not name.endswith("."+fmt): raise ValueError("File extension must match artifact format")
    if fmt in ("txt","md","html"):
        if not isinstance(content,str): raise ValueError("Text artifact requires a string")
        raw=content.encode()
    elif fmt=="json": raw=encode(content).encode()
    elif fmt=="csv":
        if not isinstance(content,list) or len(content)>10000 or any(not isinstance(row,list) for row in content):
            raise ValueError("CSV content must be rows")
        buffer=io.StringIO(newline=""); writer=csv.writer(buffer)
        for row in content:
            if len(row)>1000: raise ValueError("Too many columns")
            writer.writerow([_csv_cell(x) for x in row])
        raw=buffer.getvalue().encode()
    else: raise ValueError("Unsupported built-in artifact type")
    return {"artifacts":[file_record(name,raw)]}
