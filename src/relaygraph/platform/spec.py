"""Strict, portable JSON workflow definitions with a non-executable expression language."""
from __future__ import annotations
from dataclasses import dataclass
from collections.abc import Mapping
import hashlib
import re
from typing import Any
from ..store import clone, encode

class SpecError(ValueError):
    pass

ID = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,63}$")
REF = re.compile(r"^(inputs|outputs)(?:\.[A-Za-z0-9_-]+)+$")
KINDS = {"value", "transform", "compare", "connector", "agent", "verify", "memory", "search", "framework", "artifact", "sandbox", "web", "browser"}
OPS = {"eq","ne","lt","lte","gt","gte","contains","exists","all","any","not"}

def check_id(value):
    if not isinstance(value,str) or not ID.fullmatch(value):
        raise SpecError(f"Invalid identifier: {value!r}")
    return value

def _keys(value, allowed, what):
    if not isinstance(value,dict) or set(value)-set(allowed):
        raise SpecError(f"Invalid fields in {what}: {sorted(set(value)-set(allowed)) if isinstance(value,dict) else type(value).__name__}")

def references(value):
    if isinstance(value,dict):
        if "$ref" in value:
            if set(value)!={"$ref"} or not isinstance(value["$ref"],str) or not REF.fullmatch(value["$ref"]):
                raise SpecError("Invalid reference; use {'$ref':'inputs.key'}")
            yield value["$ref"]
        else:
            for item in value.values():
                yield from references(item)
    elif isinstance(value,list):
        for item in value:
            yield from references(item)

class MissingReference(KeyError):
    pass

def resolve(value,context):
    if isinstance(value,dict):
        if "$ref" in value:
            result=context
            for segment in value["$ref"].split("."):
                if isinstance(result,dict) and segment in result:
                    result=result[segment]
                elif isinstance(result,list) and segment.isdigit() and int(segment)<len(result):
                    result=result[int(segment)]
                else:
                    raise MissingReference(value["$ref"])
            return clone(result)
        return {k:resolve(v,context) for k,v in value.items()}
    if isinstance(value,list):
        return [resolve(v,context) for v in value]
    return value

def predicate(expr,context):
    _keys(expr,{"op","left","right","items","item"},"predicate")
    op=expr.get("op")
    if op not in OPS:
        raise SpecError("Unknown predicate operation")
    if op in {"all","any"}:
        items=expr.get("items")
        if not isinstance(items,list) or not items:
            raise SpecError("Compound predicate requires items")
        return (all if op=="all" else any)(predicate(x,context) for x in items)
    if op=="not":
        return not predicate(expr["item"],context)
    if "left" not in expr or (op!="exists" and "right" not in expr):
        raise SpecError("Comparison missing operand")
    if op=="exists":
        try: resolve(expr["left"],context); return True
        except MissingReference: return False
    left,right=resolve(expr["left"],context),resolve(expr["right"],context)
    if op=="eq": return left==right
    if op=="ne": return left!=right
    if op=="contains":
        if not isinstance(left,(list,dict,str)):
            raise SpecError("contains requires a collection")
        return right in left
    if type(left) not in (int,float) or type(right) not in (int,float):
        raise SpecError("Ordered comparisons require numeric operands")
    return {"lt":lambda:left<right,"lte":lambda:left<=right,"gt":lambda:left>right,"gte":lambda:left>=right}[op]()

def validate_predicate(expr):
    _keys(expr,{"op","left","right","items","item"},"predicate")
    op=expr.get("op")
    if op not in OPS:
        raise SpecError("Unknown predicate operation")
    if op in {"all","any"}:
        if not isinstance(expr.get("items"),list) or not expr["items"]:
            raise SpecError("Compound predicate requires items")
        for item in expr["items"]: validate_predicate(item)
    elif op=="not":
        validate_predicate(expr.get("item"))
    elif "left" not in expr or (op!="exists" and "right" not in expr):
        raise SpecError("Comparison missing operand")
    list(references(expr))

# Deliberately bounded, interoperable JSON Schema subset for workflow input contracts.
def validate_input_schema(schema,depth=0):
    if depth>12 or not isinstance(schema,dict): raise SpecError("Invalid input schema")
    kind=schema.get("type")
    allowed={"type","description"}
    if kind=="object": allowed|={"properties","required","additionalProperties"}
    elif kind=="array": allowed|={"items"}
    elif kind not in ("string","number","integer","boolean","null"): raise SpecError("Unsupported input schema type")
    _keys(schema,allowed,"input schema")
    if "description" in schema and not isinstance(schema["description"],str): raise SpecError("Invalid schema description")
    if kind=="object":
        props=schema.get("properties",{}); req=schema.get("required",[])
        if not isinstance(props,dict) or not isinstance(req,list) or any(not isinstance(x,str) for x in req) or len(set(req))!=len(req) or set(req)-set(props):
            raise SpecError("Invalid input schema properties or required fields")
        if type(schema.get("additionalProperties",True)) is not bool: raise SpecError("additionalProperties must be boolean")
        for child in props.values(): validate_input_schema(child,depth+1)
    if kind=="array":
        if "items" not in schema: raise SpecError("Array schema requires items")
        validate_input_schema(schema["items"],depth+1)

def validate_input_value(schema,value,path="inputs"):
    kind=schema["type"]
    valid={"object":lambda:isinstance(value,dict),"array":lambda:isinstance(value,list),
        "string":lambda:isinstance(value,str),"number":lambda:type(value) in (int,float),
        "integer":lambda:type(value) is int,"boolean":lambda:type(value) is bool,"null":lambda:value is None}
    if not valid[kind](): raise SpecError(f"{path}: expected {kind}")
    if kind=="object":
        props=schema.get("properties",{})
        if set(schema.get("required",[]))-set(value): raise SpecError(f"{path}: missing required fields")
        if schema.get("additionalProperties",True) is False and set(value)-set(props): raise SpecError(f"{path}: unexpected fields")
        for k,v in value.items():
            if k in props: validate_input_value(props[k],v,path+"."+k)
    if kind=="array":
        for i,v in enumerate(value): validate_input_value(schema["items"],v,path+"."+str(i))

@dataclass(frozen=True)
class Workflow:
    document: dict
    @classmethod
    def parse(cls, value):
        value=clone(value)
        _keys(value,{"name","version","description","nodes","input_schema"},"workflow")
        check_id(value.get("name"))
        if not isinstance(value.get("version"),str) or not value["version"]:
            raise SpecError("Workflow version must be a nonempty string")
        if "input_schema" in value:
            validate_input_schema(value["input_schema"])
            if value["input_schema"]["type"]!="object": raise SpecError("Input schema root must be object")
        nodes=value.get("nodes")
        if not isinstance(nodes,list) or not 1<=len(nodes)<=200:
            raise SpecError("One to 200 nodes required")
        mapping={}
        for n in nodes:
            _keys(n,{"id","kind","needs","config","when","join","approval","retry","timeout"},"node")
            name=check_id(n.get("id"))
            if name in mapping: raise SpecError("Duplicate node")
            if n.get("kind") not in KINDS: raise SpecError("Unknown node kind")
            if not isinstance(n.get("needs",[]),list) or any(not isinstance(d,str) for d in n.get("needs",[])):
                raise SpecError("needs must be a list of identifiers")
            if len(set(n.get("needs",[])))!=len(n.get("needs",[])): raise SpecError("Duplicate dependencies")
            if n.get("join","all") not in ("all","settled"): raise SpecError("Unknown join mode")
            if not isinstance(n.get("config",{}),dict): raise SpecError("config must be an object")
            config=n.get("config",{})
            if n["kind"] in {"compare","verify"}:
                validate_predicate(config.get("predicate"))
            if n["kind"]=="value" and "value" not in config:
                raise SpecError("value node requires value")
            if n["kind"]=="agent":
                if not isinstance(config.get("models"),list) or not 1<=len(config["models"])<=8 or "prompt" not in config:
                    raise SpecError("agent requires one to eight model routes and prompt")
                for key,maximum in (("max_turns",32),("max_calls",128),("max_tokens",1000000)):
                    if key in config and (type(config[key]) is not int or not 1<=config[key]<=maximum):
                        raise SpecError(f"Invalid {key}")
                if config.get("route_policy","ordered") not in ("ordered","cost","latency"):
                    raise SpecError("Unknown model route policy")
                for model in config["models"]:
                    if not isinstance(model,dict) or "provider" not in model or "model" not in model:
                        raise SpecError("Invalid model route")
                    for key in ("input_per_million","output_per_million","expected_latency_ms"):
                        if key in model and (type(model[key]) not in (float,int) or model[key]<0):
                            raise SpecError("Invalid route metric")
            if "when" in n: validate_predicate(n["when"])
            if "approval" in n and (not isinstance(n["approval"],str) or not n["approval"].strip()):
                raise SpecError("approval must be nonempty text")
            retry=n.get("retry",{})
            _keys(retry,{"attempts","delay"},"retry")
            if type(retry.get("attempts",1)) is not int or not 1<=retry.get("attempts",1)<=10: raise SpecError("attempts range: 1-10")
            if type(retry.get("delay",.5)) not in (int,float) or not 0<=retry.get("delay",.5)<=3600: raise SpecError("Invalid retry delay")
            if type(n.get("timeout",60)) not in (int,float) or not 0<n.get("timeout",60)<=3600: raise SpecError("Invalid timeout")
            n.setdefault("needs",[]); n.setdefault("config",{}); n.setdefault("join","all")
            n.setdefault("retry",{"attempts":1,"delay":.5}); n.setdefault("timeout",60)
            mapping[name]=n
        order=[]; remaining=set(mapping); closure={}
        while remaining:
            ready=sorted(n for n in remaining if set(mapping[n]["needs"])<=set(order))
            if not ready: raise SpecError("Cycle or unknown dependency")
            for name in ready:
                predecessors=set(mapping[name]["needs"])
                closure[name]=predecessors.union(*(closure[d] for d in predecessors))
                for ref in references([mapping[name]["config"],mapping[name].get("when",{})]):
                    if ref.startswith("outputs.") and ref.split(".")[1] not in closure[name]:
                        raise SpecError(f"{name}: output reference must target an ancestor: {ref}")
                order.append(name)
            remaining-=set(ready)
        value["nodes"]=[mapping[n] for n in order]
        return cls(value)
    def validate_inputs(self,inputs):
        if not isinstance(inputs,dict): raise SpecError("Inputs must be an object")
        if "input_schema" in self.document: validate_input_value(self.document["input_schema"],inputs)
    @property
    def digest(self):
        return hashlib.sha256(encode(self.document).encode()).hexdigest()
    @property
    def nodes(self):
        return self.document["nodes"]
