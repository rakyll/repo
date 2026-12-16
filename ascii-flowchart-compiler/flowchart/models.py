"""Data models for the ASCII Flowchart Compiler."""

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Node:
    id: str
    label: str
    style: Optional[str] = None
    max_width: Optional[int] = None


@dataclass
class Edge:
    source: str
    target: str
    label: Optional[str] = None


@dataclass
class Graph:
    nodes: List[Node] = field(default_factory=list)
    edges: List[Edge] = field(default_factory=list)
    direction: str = "TB"
    style: str = "single"
    max_width: int = 24
