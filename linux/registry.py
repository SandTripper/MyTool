"""任务注册表。组名即子命令，例如 service.create → mytool service create。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

REGISTRY: Dict[str, "Task"] = {}


@dataclass(frozen=True)
class Param:
    name: str
    kind: str = "str"          # str | int | bool
    default: Any = None
    help: str = ""
    choices: Tuple[str, ...] = ()
    required: bool = False

    @property
    def cli(self) -> str:
        return "--" + self.name.replace("_", "-")


@dataclass
class Task:
    name: str
    func: Callable[..., Any]
    desc: str = ""
    params: Tuple[Param, ...] = ()
    needs_root: bool = False
    danger: str = "safe"       # safe | caution | high
    examples: Tuple[str, ...] = ()
    steps: Tuple[str, ...] = ()

    @property
    def group(self) -> str:
        return self.name.split(".", 1)[0]

    @property
    def short(self) -> str:
        return self.name.split(".")[-1]


def task(name: str, desc: str = "", *, params: Sequence[Param] = (),
         needs_root: bool = False, danger: str = "safe",
         examples: Sequence[str] = (), steps: Sequence[str] = ()):
    def deco(fn):
        if name in REGISTRY:
            raise ValueError(f"任务重名: {name}")
        REGISTRY[name] = Task(name=name, func=fn, desc=desc or (fn.__doc__ or "").strip().splitlines()[0],
                              params=tuple(params), needs_root=needs_root, danger=danger,
                              examples=tuple(examples), steps=tuple(steps))
        return fn
    return deco


def all_tasks() -> List[Task]:
    return sorted(REGISTRY.values(), key=lambda t: t.name)


def groups() -> Dict[str, List[Task]]:
    out: Dict[str, List[Task]] = {}
    for t in all_tasks():
        out.setdefault(t.group, []).append(t)
    return out


def find(name: str) -> Optional[Task]:
    if name in REGISTRY:
        return REGISTRY[name]
    hits = [t for t in REGISTRY.values() if t.name.endswith("." + name) or t.short == name]
    return hits[0] if len(hits) == 1 else None
