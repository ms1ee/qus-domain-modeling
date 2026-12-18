"""
Path calculation for the Beijing Subway network.

Implements a binary-heap priority queue (``MinPQ``) and Dijkstra's shortest
path algorithm (``ShortestPath``) with support for three query modes, a
maximum transfer limit, and line preferences.

Complexity: Dijkstra with a binary heap runs in O((V + E) log V).
"""

from __future__ import annotations

from typing import Any, Optional

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance (meters) added per transfer in comprehensive mode.
TRANSFER_PENALTY_M = 1000.0
# Equivalent distance (meters) added for riding a non-preferred line.
PREFERRED_LINE_PENALTY_M = 300.0


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of ``MODES``.
        max_transfers: maximum number of line changes allowed, or None.
        preferred_lines: list of preferred line names (empty means no preference).
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[list[str]] = None,
    ) -> None:
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: list[str] = list(preferred_lines) if preferred_lines else []

    def validate(self) -> None:
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in MODES:
            raise ValueError(f"Unsupported mode '{self.mode}'")
        if self.max_transfers is not None:
            if not isinstance(self.max_transfers, int) or isinstance(self.max_transfers, bool):
                raise ValueError("max_transfers must be an integer")
            if self.max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")


class MinPQ:
    """Min priority queue implemented as a binary heap.

    Entries are ``(key, sequence, item)`` so that equal keys are served in
    insertion order and items never need to be compared directly.
    """

    def __init__(self, capacity: int = 16) -> None:
        self._heap: list[tuple[Any, int, Any]] = []
        self._seq = 0
        self.capacity = max(1, capacity)

    @property
    def size(self) -> int:
        return len(self._heap)

    def is_empty(self) -> bool:
        return not self._heap

    def insert(self, item: Any, key: Any) -> None:
        """Insert an item with the given priority key."""
        self._heap.append((key, self._seq, item))
        self._seq += 1
        self._swim(len(self._heap) - 1)
        if len(self._heap) > self.capacity:
            self.capacity *= 2

    def min_item(self) -> Any:
        """Return the item with the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][2]

    def del_min(self) -> tuple[Any, Any]:
        """Remove and return ``(item, key)`` with the smallest key."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sink(0)
        return top[2], top[0]

    def _less(self, i: int, j: int) -> bool:
        return self._heap[i][:2] < self._heap[j][:2]

    def _swap(self, i: int, j: int) -> None:
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]

    def _swim(self, k: int) -> None:
        while k > 0:
            parent = (k - 1) // 2
            if self._less(k, parent):
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sink(self, k: int) -> None:
        n = len(self._heap)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._less(child + 1, child):
                child += 1
            if self._less(child, k):
                self._swap(k, child)
                k = child
            else:
                break


class ShortestPath:
    """Dijkstra's algorithm from a source station over a ``Graph``.

    Attributes:
        dist_to: real travelled distance (meters) from the source to each reached station.
        edge_to: mapping station -> (predecessor station, Edge) used for backtracking.

    The search key depends on the mode:
        shortest_distance -> weighted distance
        least_transfer    -> (transfers, weighted distance)
        comprehensive     -> weighted distance + TRANSFER_PENALTY_M * transfers

    Transfer and preference bookkeeping is kept per station label. Because a
    station is a single node, a transfer happens whenever consecutive edges on
    a path belong to different lines.
    """

    def __init__(self, graph: Graph, source: str, config: Optional[PathfindingConfig] = None) -> None:
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.config.validate()
        if not graph.contains(source):
            raise ValueError(f"Source station '{source}' is not in the graph")

        self.dist_to: dict[str, float] = {source: 0.0}
        self.edge_to: dict[str, tuple[str, Edge]] = {}
        self._weighted: dict[str, float] = {source: 0.0}
        self._transfers: dict[str, int] = {source: 0}
        self._last_line: dict[str, Optional[str]] = {source: None}
        self._keys: dict[str, tuple] = {source: self._make_key(0.0, 0)}
        self._run()

    def _make_key(self, weighted: float, transfers: int) -> tuple:
        """Build the priority key for a label according to the query mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (float(transfers), weighted)
        if mode == MODE_COMPREHENSIVE:
            return (weighted + TRANSFER_PENALTY_M * transfers,)
        return (weighted,)

    def _run(self) -> None:
        """Main Dijkstra loop using MinPQ with lazy deletion."""
        pq = MinPQ()
        pq.insert(self.source, self._keys[self.source])
        done: set[str] = set()
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        while not pq.is_empty():
            v, _ = pq.del_min()
            if v in done:
                continue
            done.add(v)

            for edge in self.graph.adjacent(v):
                w = edge.other(v)
                if w in done:
                    continue

                last = self._last_line[v]
                transfers = self._transfers[v] + (1 if last is not None and last != edge.line else 0)
                if max_transfers is not None and transfers > max_transfers:
                    continue

                penalty = PREFERRED_LINE_PENALTY_M if preferred and edge.line not in preferred else 0.0
                weighted = self._weighted[v] + edge.weight + penalty
                key = self._make_key(weighted, transfers)

                if w not in self._keys or key < self._keys[w]:
                    self._keys[w] = key
                    self._weighted[w] = weighted
                    self._transfers[w] = transfers
                    self._last_line[w] = edge.line
                    self.dist_to[w] = self.dist_to[v] + edge.distance
                    self.edge_to[w] = (v, edge)
                    pq.insert(w, key)

    def has_path_to(self, target: str) -> bool:
        """True if the target station is reachable under the configuration."""
        return target in self.dist_to

    def path_with_edges(self, target: str) -> tuple[list[str], list[Edge]]:
        """Backtrack the path from the source to ``target``.

        Returns:
            (list of station numbers from source to target, list of Edges in order).
            If the target is unreachable, returns ([], []).
        """
        if not self.has_path_to(target):
            return [], []
        nodes = [target]
        edges: list[Edge] = []
        current = target
        while current != self.source:
            previous, edge = self.edge_to[current]
            edges.append(edge)
            nodes.append(previous)
            current = previous
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: str) -> int:
        """Number of line changes along the path to ``target``."""
        _, edges = self.path_with_edges(target)
        return sum(1 for a, b in zip(edges, edges[1:]) if a.line != b.line)
