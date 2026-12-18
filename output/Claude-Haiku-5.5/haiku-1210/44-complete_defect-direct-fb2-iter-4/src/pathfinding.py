"""Shortest path computation for the subway network.

Implements a binary-heap priority queue (``MinPQ``) and Dijkstra's algorithm
(``ShortestPath``). The search runs over states ``(station, arrival_line)``
so that line changes (transfers) can be penalised, limited, and counted.

Modes:
    shortest_distance - minimise total travelled distance only
    least_transfer    - minimise transfers first, distance second
    comprehensive     - balance distance and transfers

The module works both as part of the ``src`` package and when ``src/`` is
placed directly on ``sys.path`` (top-level module import).
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Tuple

try:
    from .models import Edge, Graph
except ImportError:  # imported as a top-level module
    from models import Edge, Graph

__all__ = [
    "VALID_MODES",
    "MinPQ",
    "PathfindingConfig",
    "ShortestPath",
    "NoPathError",
]

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")


class NoPathError(Exception):
    """Raised when no path exists between the requested stations."""


class MinPQ:
    """Min priority queue implemented as a binary heap.

    Insert and delete-min run in O(log n), giving the O((V+E) log V) bound
    for Dijkstra's algorithm.
    """

    def __init__(self) -> None:
        self._keys: List[float] = []
        self._values: List[object] = []

    def __len__(self) -> int:
        return len(self._keys)

    def is_empty(self) -> bool:
        return not self._keys

    def min_key(self) -> float:
        if not self._keys:
            raise IndexError("priority queue is empty")
        return self._keys[0]

    def insert(self, key: float, value: object) -> None:
        self._keys.append(key)
        self._values.append(value)
        self._swim(len(self._keys) - 1)

    def del_min(self) -> Tuple[float, object]:
        if not self._keys:
            raise IndexError("priority queue is empty")
        key = self._keys[0]
        value = self._values[0]
        last = len(self._keys) - 1
        self._swap(0, last)
        self._keys.pop()
        self._values.pop()
        if self._keys:
            self._sink(0)
        return key, value

    def _swap(self, i: int, j: int) -> None:
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._values[i], self._values[j] = self._values[j], self._values[i]

    def _swim(self, k: int) -> None:
        while k > 0:
            parent = (k - 1) // 2
            if self._keys[k] < self._keys[parent]:
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sink(self, k: int) -> None:
        n = len(self._keys)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._keys[child + 1] < self._keys[child]:
                child += 1
            if self._keys[k] <= self._keys[child]:
                break
            self._swap(k, child)
            k = child


class PathfindingConfig:
    """Query configuration.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: Lines to prefer; edges on other lines are strongly
            penalised, so a preferred route is chosen whenever one exists.
    """

    def __init__(
        self,
        mode: str = "shortest_distance",
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[Iterable[str]] = None,
    ) -> None:
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines or [])

    def validate(self) -> None:
        if self.mode not in VALID_MODES:
            raise ValueError(f"unknown mode {self.mode!r}, expected one of {VALID_MODES}")
        if self.max_transfers is not None and self.max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")


class ShortestPath:
    """Dijkstra shortest path search from a single source station.

    Attributes:
        dist_to: Actual travelled distance (meters) from the source to each
            reachable station along the chosen path.
        transfers_to: Number of transfers along the chosen path to each station.
    """

    # Extra cost (in equivalent meters) added for each transfer, per mode.
    TRANSFER_PENALTY = {
        "shortest_distance": 0.0,
        "least_transfer": 10_000_000.0,
        "comprehensive": 1000.0,
    }
    # Extra cost added when an edge is not on a preferred line.
    PREFERENCE_PENALTY = 1_000_000.0

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.config.validate()
        if not graph.has_vertex(source):
            raise ValueError(f"source station {source} is not in the graph")

        self.dist_to: Dict[int, int] = {}
        self.transfers_to: Dict[int, int] = {}
        self._best_state: Dict[int, Tuple[int, Optional[str]]] = {}
        self._parent: Dict[Tuple[int, Optional[str]], Tuple[Tuple[int, Optional[str]], Edge]] = {}
        self._run()

    def _run(self) -> None:
        penalty = self.TRANSFER_PENALTY[self.config.mode]
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        start = (self.source, None)
        cost: Dict[Tuple[int, Optional[str]], float] = {start: 0.0}
        dist: Dict[Tuple[int, Optional[str]], int] = {start: 0}
        trans: Dict[Tuple[int, Optional[str]], int] = {start: 0}
        settled = set()

        pq = MinPQ()
        pq.insert(0.0, start)

        while not pq.is_empty():
            c, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            station, line = state

            # Costs are settled in non-decreasing order, so the first settled
            # state of a station is its optimal one.
            if station not in self.dist_to:
                self.dist_to[station] = dist[state]
                self.transfers_to[station] = trans[state]
                self._best_state[station] = state

            for edge in self.graph.adjacent(station):
                is_transfer = line is not None and edge.line != line
                new_trans = trans[state] + (1 if is_transfer else 0)
                if max_transfers is not None and new_trans > max_transfers:
                    continue

                step = float(edge.weight)
                if is_transfer:
                    step += penalty
                if preferred and edge.line not in preferred:
                    step += self.PREFERENCE_PENALTY

                nxt = (edge.dest, edge.line)
                if nxt in settled:
                    continue
                new_cost = c + step
                if new_cost < cost.get(nxt, float("inf")):
                    cost[nxt] = new_cost
                    dist[nxt] = dist[state] + edge.weight
                    trans[nxt] = new_trans
                    self._parent[nxt] = (state, edge)
                    pq.insert(new_cost, nxt)

    def has_path_to(self, target: int) -> bool:
        return target in self._best_state

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return the station numbers and edges of the path from source to target.

        Returns:
            (stations, edges) where ``stations[0]`` is the source,
            ``stations[-1]`` is the target and ``len(edges) == len(stations) - 1``.

        Raises:
            NoPathError: If the target is unreachable under the configuration.
        """
        if target not in self._best_state:
            raise NoPathError(f"no path from station {self.source} to station {target}")
        state = self._best_state[target]
        edges: List[Edge] = []
        while state in self._parent:
            prev_state, edge = self._parent[state]
            edges.append(edge)
            state = prev_state
        edges.reverse()
        stations = [self.source] + [e.dest for e in edges]
        return stations, edges

    def get_transfer_count(self, target: int) -> int:
        """Number of line changes along the path from source to target."""
        _, edges = self.path_with_edges(target)
        count = 0
        for prev, cur in zip(edges, edges[1:]):
            if prev.line != cur.line:
                count += 1
        return count
