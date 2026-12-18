"""Path finding: a heap-based priority queue and Dijkstra shortest path search.

The search runs over states ``(station number, arrival line)`` so that line
changes (transfers) can be counted and constrained. Edge weights are the
physical distances in meters. Costs are compared as tuples, which gives:

* ``shortest_distance``: minimize total distance (plus line-preference penalty);
* ``least_transfer``: minimize transfers first, then distance;
* ``comprehensive``: minimize distance plus a penalty per transfer.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from itertools import count
from typing import Any

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Extra cost (in meters) charged per transfer in comprehensive mode.
TRANSFER_PENALTY_METERS = 500.0
# Extra cost (in meters) charged for riding a line not in the preference list.
LINE_PREFERENCE_PENALTY_METERS = 300.0


class MinPQ:
    """Binary min-heap priority queue.

    Items are stored as ``(key, sequence, value)``; the monotonically
    increasing sequence number breaks ties so values are never compared.
    All operations are O(log n) except ``is_empty``/``size`` which are O(1).
    """

    def __init__(self):
        self._heap: list[tuple[Any, int, Any]] = []
        self._counter = count()

    @property
    def size(self) -> int:
        """Number of items in the queue."""
        return len(self._heap)

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._heap

    def min_key(self) -> Any:
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def insert(self, key: Any, value: Any) -> None:
        """Insert ``value`` with priority ``key``."""
        self._heap.append((key, next(self._counter), value))
        self._sift_up(len(self._heap) - 1)

    def del_min(self) -> tuple[Any, Any]:
        """Remove and return ``(key, value)`` with the smallest key."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sift_down(0)
        return top[0], top[2]

    def _less(self, i: int, j: int) -> bool:
        a = self._heap[i]
        b = self._heap[j]
        return (a[0], a[1]) < (b[0], b[1])

    def _swap(self, i: int, j: int) -> None:
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]

    def _sift_up(self, k: int) -> None:
        while k > 0:
            parent = (k - 1) // 2
            if self._less(k, parent):
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sift_down(self, k: int) -> None:
        n = len(self._heap)
        while True:
            left = 2 * k + 1
            right = left + 1
            smallest = k
            if left < n and self._less(left, smallest):
                smallest = left
            if right < n and self._less(right, smallest):
                smallest = right
            if smallest == k:
                break
            self._swap(k, smallest)
            k = smallest


@dataclass
class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum number of allowed transfers, or None for no limit.
        preferred_lines: Lines preferred by the passenger (may be empty).
    """

    mode: str = MODE_SHORTEST_DISTANCE
    max_transfers: int | None = None
    preferred_lines: list[str] = field(default_factory=list)

    def __post_init__(self):
        if self.mode not in VALID_MODES:
            raise ValueError(f"unsupported mode '{self.mode}'")
        if self.max_transfers is not None and self.max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")


class _SearchState:
    """Best known label of a (station, arrival line) search state."""

    __slots__ = ("node", "line", "cost", "weighted", "distance",
                 "transfers", "pred", "edge")

    def __init__(self, node, line, cost, weighted, distance,
                 transfers, pred, edge):
        self.node = node
        self.line = line
        self.cost = cost
        self.weighted = weighted
        self.distance = distance
        self.transfers = transfers
        self.pred = pred
        self.edge = edge


class ShortestPath:
    """Dijkstra-based shortest path computation from a single source.

    Complexity: O((V + E) log V) with the binary-heap ``MinPQ``, where the
    state space is bounded by the number of (station, line) pairs.

    Attributes:
        dist_to: Mapping station number -> actual distance (meters) of the
            best path from the source. Only reachable stations are present.
    """

    def __init__(self, graph: Graph, source: int, config: PathfindingConfig | None = None):
        if not graph.has_node(source):
            raise ValueError(f"source {source} is not a node of the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        if self.config.mode not in VALID_MODES:
            raise ValueError(f"unsupported mode '{self.config.mode}'")
        self.dist_to: dict[int, float] = {}
        self._states: dict[tuple, _SearchState] = {}
        self._best_states: dict[int, _SearchState] = {}
        self._search()

    # ----- cost model ----------------------------------------------------
    def _cost_key(self, weighted: float, transfers: int) -> tuple:
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, weighted)
        if mode == MODE_COMPREHENSIVE:
            return (weighted + TRANSFER_PENALTY_METERS * transfers,)
        return (weighted,)

    def _preference_penalty(self, edge: Edge) -> float:
        prefs = self.config.preferred_lines
        if not prefs or edge.line in prefs:
            return 0.0
        return LINE_PREFERENCE_PENALTY_METERS

    # ----- search --------------------------------------------------------
    def _search(self) -> None:
        start_key = (self.source, None)
        start = _SearchState(self.source, None, self._cost_key(0.0, 0),
                             0.0, 0.0, 0, None, None)
        self._states[start_key] = start

        pq = MinPQ()
        pq.insert(start.cost, start_key)
        settled: set[tuple] = set()
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            _, key = pq.del_min()
            if key in settled:
                continue
            settled.add(key)
            state = self._states[key]

            for edge in self.graph.adjacent(state.node):
                nxt = edge.other(state.node)
                transfers = state.transfers
                if state.line is not None and edge.line != state.line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue
                new_key = (nxt, edge.line)
                if new_key in settled:
                    continue
                weighted = state.weighted + edge.distance + self._preference_penalty(edge)
                new_cost = self._cost_key(weighted, transfers)
                existing = self._states.get(new_key)
                if existing is not None and not (new_cost < existing.cost):
                    continue
                self._states[new_key] = _SearchState(
                    nxt, edge.line, new_cost, weighted,
                    state.distance + edge.distance, transfers, key, edge)
                pq.insert(new_cost, new_key)

        for st in self._states.values():
            best = self._best_states.get(st.node)
            if best is None or st.cost < best.cost:
                self._best_states[st.node] = st
        self.dist_to = {node: st.distance for node, st in self._best_states.items()}

    # ----- queries -------------------------------------------------------
    def has_path_to(self, target: int) -> bool:
        """Return True if ``target`` is reachable from the source."""
        return target in self._best_states

    def distance_to(self, target: int) -> float:
        """Return the distance to ``target`` (``math.inf`` if unreachable)."""
        return self.dist_to.get(target, math.inf)

    def path_with_edges(self, target: int) -> tuple[list[int], list[Edge]]:
        """Return the station numbers and edges of the best path to ``target``.

        Returns:
            ``(stations, edges)`` where ``stations`` starts with the source and
            ends with ``target``, and ``edges`` has one fewer element. Both are
            empty lists if ``target`` is unreachable.
        """
        state = self._best_states.get(target)
        if state is None:
            return [], []
        nodes: list[int] = []
        edges: list[Edge] = []
        current = state
        while current.pred is not None:
            nodes.append(current.node)
            edges.append(current.edge)
            current = self._states[current.pred]
        nodes.append(current.node)
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the best path to ``target``.

        Returns 0 if the target is unreachable or equals the source.
        """
        state = self._best_states.get(target)
        return state.transfers if state is not None else 0
