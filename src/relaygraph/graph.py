"""Deterministic DAG scheduling with branch decisions and durable wave commits."""
from __future__ import annotations
import asyncio
import hashlib
import inspect
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable
from .store import Store, clone, encode

class GraphError(ValueError):
    pass

@dataclass(frozen=True)
class Retry:
    attempts: int = 1
    delay: float = 0.1
    def __post_init__(self):
        if self.attempts < 1 or self.delay < 0:
            raise ValueError("Invalid retry policy")

@dataclass(frozen=True)
class Approval:
    prompt: str

@dataclass(frozen=True)
class Context:
    run_id: str
    node: str
    inputs: dict
    outputs: dict
    store: Store
    @property
    def operation_id(self):
        return f"{self.run_id}:{self.node}"
    def remember(self, key, value):
        self.store.remember(self.run_id, key, value)
    def recall(self, key, default=None):
        return self.store.recall(self.run_id, key, default)

@dataclass(frozen=True)
class Node:
    name: str
    fn: Callable
    needs: tuple[str, ...] = ()
    when: Callable[[Context], bool] | None = None
    approval: Approval | None = None
    retry: Retry = field(default_factory=Retry)
    timeout: float = 60
    def __post_init__(self):
        if not self.name or self.timeout <= 0:
            raise ValueError("Invalid node name or timeout")
        if len(set(self.needs)) != len(self.needs):
            raise GraphError("Duplicate dependencies")

class Graph:
    def __init__(self, *nodes: Node, version: str = "1"):
        self.nodes = {node.name: node for node in nodes}
        if not nodes or len(self.nodes) != len(nodes):
            raise GraphError("Graph must have unique, nonempty nodes")
        self.version = version
        remaining = set(self.nodes)
        resolved = set()
        for n in nodes:
            if set(n.needs) - self.nodes.keys():
                raise GraphError(f"Unknown dependency of {n.name}")
        while remaining:
            ready = {n for n in remaining if set(self.nodes[n].needs) <= resolved}
            if not ready:
                raise GraphError("Graph contains a cycle")
            resolved |= ready
            remaining -= ready
    @property
    def signature(self):
        # Explicit application version must change when callable behavior changes.
        shape = [(n.name, sorted(n.needs), bool(n.when),
                  n.approval.prompt if n.approval else None,
                  n.retry.attempts, n.retry.delay, n.timeout)
                 for n in sorted(self.nodes.values(), key=lambda n: n.name)]
        return hashlib.sha256(encode([self.version, shape]).encode()).hexdigest()

@dataclass(frozen=True)
class Result:
    run_id: str
    status: str
    outputs: dict
    nodes: dict
    pending: dict
    errors: dict

class Runner:
    def __init__(self, graph: Graph, store: Store, concurrency: int = 8):
        if concurrency < 1:
            raise ValueError("Concurrency must be positive")
        self.graph, self.store, self.concurrency = graph, store, concurrency
        self._active = set()
    async def run(self, inputs: dict, run_id: str | None = None):
        run_id = run_id or uuid.uuid4().hex
        snap = dict(inputs=clone(inputs), outputs={}, nodes={n:"waiting" for n in self.graph.nodes},
                    decisions={}, pending={}, errors={}, status="running")
        self.store.create(run_id, self.graph.signature, snap)
        return await self.resume(run_id)
    async def resume(self, run_id: str, approvals: dict[str, bool] | None = None,
                     retry_failed: bool = False):
        if run_id in self._active:
            raise RuntimeError("Run already active in this Runner")
        self._active.add(run_id)
        try:
            return await self._resume(run_id, approvals or {}, retry_failed)
        finally:
            self._active.remove(run_id)
    def _context(self, run_id, name, snap):
        # Sibling nodes see the same committed snapshot, not writes from their wave.
        return Context(run_id, name, clone(snap["inputs"]), clone(snap["outputs"]), self.store)
    async def _execute(self, node, context, semaphore):
        async with semaphore:
            for i in range(1, node.retry.attempts + 1):
                start = time.perf_counter()
                self.store.event(context.run_id, dict(type="attempt", node=node.name, attempt=i))
                try:
                    if not inspect.iscoroutinefunction(node.fn):
                        raise TypeError("Node functions must be async; offload blocking work explicitly")
                    attempt_context = Context(context.run_id, context.node, clone(context.inputs),
                                              clone(context.outputs), context.store)
                    output = await asyncio.wait_for(node.fn(attempt_context), node.timeout)
                    return node.name, "done", clone(output), dict(
                        type="node_finished", node=node.name, attempt=i,
                        elapsed_ms=round((time.perf_counter()-start)*1000,3))
                except Exception as exc:
                    error = f"{type(exc).__name__}: {exc}"
                    self.store.event(context.run_id, dict(type="attempt_failed",node=node.name,
                                                         attempt=i,error=error))
                    if i < node.retry.attempts:
                        await asyncio.sleep(node.retry.delay * 2**(i-1))
            return node.name, "failed", error, dict(type="node_failed",node=node.name,error=error)
    async def _resume(self, run_id, approvals, retry_failed):
        signature, snap, revision = self.store.load(run_id)
        if signature != self.graph.signature:
            raise GraphError("Checkpoint graph/version mismatch")
        states = snap["nodes"]
        if any(type(v) is not bool for v in approvals.values()):
            raise ValueError("Approval decisions must be bool")
        if set(approvals) - snap["pending"].keys():
            raise GraphError("Approval targets must be pending")
        if retry_failed:
            for name in states:
                if states[name] == "failed":
                    states[name] = "waiting"
                    snap["errors"].pop(name, None)
        for name, allowed in approvals.items():
            snap["decisions"][name] = allowed
            snap["pending"].pop(name)
            if not allowed:
                states[name] = "skipped"
        revision = self.store.save(run_id, snap, revision, [
            dict(type="approval",node=n,allowed=v) for n,v in approvals.items()])
        semaphore = asyncio.Semaphore(self.concurrency)
        while True:
            runnable, events = [], []
            changed = False
            for name in sorted(states):
                if states[name] != "waiting":
                    continue
                node = self.graph.nodes[name]
                if not all(states[d] in ("done","skipped") for d in node.needs):
                    continue
                if name in snap["pending"]:
                    continue
                try:
                    # Default: all dependencies must succeed. An explicit predicate can
                    # implement any-of joins over completed/skipped predecessors.
                    context = self._context(run_id,name,snap)
                    selected = (node.when(context) if node.when else
                                all(states[d] == "done" for d in node.needs))
                    if type(selected) is not bool:
                        raise TypeError("Routing predicate must return bool")
                except Exception as exc:
                    states[name] = "failed"
                    snap["errors"][name] = f"{type(exc).__name__}: {exc}"
                    events.append(dict(type="node_failed",node=name,error=snap["errors"][name]))
                    changed = True
                    continue
                if not selected:
                    states[name] = "skipped"
                    events.append(dict(type="node_skipped",node=name))
                    changed = True
                elif node.approval and name not in snap["decisions"]:
                    snap["pending"][name] = node.approval.prompt
                    events.append(dict(type="approval_requested",node=name))
                    changed = True
                else:
                    runnable.append(node)
            if changed:
                revision = self.store.save(run_id,snap,revision,events)
            if runnable:
                results = await asyncio.gather(*(self._execute(n,self._context(run_id,n.name,snap),
                                                                 semaphore) for n in runnable))
                for name, status, value, event in results:
                    states[name] = status
                    snap["outputs" if status == "done" else "errors"][name] = value
                revision = self.store.save(run_id,snap,revision,[r[3] for r in results])
                continue
            if changed:
                continue
            status = ("failed" if "failed" in states.values() else "paused" if snap["pending"]
                      else "completed" if all(v in ("done","skipped") for v in states.values())
                      else "blocked")
            snap["status"] = status
            self.store.save(run_id,snap,revision,[dict(type="run_status",status=status)])
            return Result(run_id,status,clone(snap["outputs"]),clone(states),
                          clone(snap["pending"]),clone(snap["errors"]))
