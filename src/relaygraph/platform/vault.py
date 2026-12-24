"""Optional host-managed encrypted credential vault; no model-facing secret API."""
from collections.abc import Mapping
import argparse
import getpass
import json
import os
import re
from .db import Database

SCHEMA = """CREATE TABLE IF NOT EXISTS credential_vault(name TEXT PRIMARY KEY, token BLOB NOT NULL);"""

def allowed_names():
    from .catalog import builtins
    from .providers import PROVIDERS
    result={o.auth_env for o in builtins().operations.values() if o.auth_env}
    result.update(p.key_env for p in PROVIDERS.values() if p.key_env)
    result.update(filter(None,os.getenv("RELAYGRAPH_VAULT_ALLOWED","").split(",")))
    return result

class Vault:
    def __init__(self,db,key,allowed=None):
        try: from cryptography.fernet import Fernet
        except ImportError: raise RuntimeError("Install relaygraph[vault] to enable encrypted credentials") from None
        self.db=db; self.crypto=Fernet(key); self.allowed=frozenset(allowed_names() if allowed is None else allowed)
    def _check(self,name):
        if name not in self.allowed or not re.fullmatch(r"[A-Z][A-Z0-9_]{0,127}",name) or name in {"RELAYGRAPH_VAULT_KEY","RELAYGRAPH_API_TOKEN"}: raise PermissionError("Credential not allowlisted")
    def set(self,name,value):
        self._check(name)
        if not isinstance(value,str) or not 1<=len(value)<=16000: raise ValueError("Invalid credential")
        token=self.crypto.encrypt(json.dumps({"name":name,"secret":value}).encode())
        with self.db.tx() as c: c.execute("INSERT INTO credential_vault VALUES(?,?) ON CONFLICT(name) DO UPDATE SET token=excluded.token",(name,token))
    def get(self,name):
        if name not in self.allowed: return None
        self._check(name)
        with self.db.connect() as c: row=c.execute("SELECT token FROM credential_vault WHERE name=?",(name,)).fetchone()
        if row is None: return None
        try:
            obj=json.loads(self.crypto.decrypt(row["token"]))
            if obj["name"]!=name or not isinstance(obj["secret"],str): raise ValueError()
            return obj["secret"]
        except Exception: raise PermissionError("Cannot decrypt configured credential") from None
    def remove(self,name):
        self._check(name)
        with self.db.tx() as c: c.execute("DELETE FROM credential_vault WHERE name=?",(name,))
    def names(self):
        with self.db.connect() as c: return [r[0] for r in c.execute("SELECT name FROM credential_vault ORDER BY name") if r[0] in self.allowed]

class CredentialEnvironment(Mapping):
    """Environment takes precedence; secrets resolve at use, not at prompt construction."""
    def __init__(self,environ,vault): self.environ,self.vault=environ,vault
    def __getitem__(self,name):
        if name in self.environ: return self.environ[name]
        v=self.vault.get(name)
        if v is None: raise KeyError(name)
        return v
    def __iter__(self): return iter(set(self.environ)|set(self.vault.names()))
    def __len__(self): return len(set(self.environ)|set(self.vault.names()))

def main(argv=None):
    p=argparse.ArgumentParser(prog="relaygraph-vault");p.add_argument("--db",default="relaygraph-platform.sqlite")
    sub=p.add_subparsers(dest="action",required=True)
    sub.add_parser("list")
    for action in ("set","remove"): sub.add_parser(action).add_argument("name")
    args=p.parse_args(argv)
    key=os.environ.get("RELAYGRAPH_VAULT_KEY")
    if not key: p.error("Set a Fernet key in RELAYGRAPH_VAULT_KEY using your secret manager")
    vault=Vault(Database(args.db),key)
    if args.action=="list": print("\n".join(vault.names()))
    elif args.action=="set": vault.set(args.name,getpass.getpass("Credential: "));print("Credential stored.")
    else: vault.remove(args.name);print("Credential removed.")
