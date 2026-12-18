"""Shortest path computation with Dijkstra's algorithm.

The search runs over states ``(station_number, line_of_last_edge)`` so that
line changes (transfers) can be counted and constrained. Three query modes
are supported:

* ``shortest_distance``: minimise the total distance.
* ``least_transfer``: minimise the number of transfers, then the distance.
* ``comprehensive``: minimise distance plus a penalty per transfer.

A soft line preference adds a penalty to every traversed edge that does not
belong to one of the preferred lines.
"""

from __future__ import annotations

import itertools
from typing import Dict, List, Optional, Sequence, Set, Tuple

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
MODES: Tuple[str, ...] = (
    MODE_SHORTEST_DISTANCE,
    MODE_LEAST_TRANSFER,
    MODE_COMPREHENSIVE,
)

# Composite-score weight: one transfer is worth this many meters of travel.
TRANSFER_PENALTY_METERS: float = 1500.0
# Soft preference penalty for traversing a non-preferred line segment.
PREFERENCE_PENALTY_METERS: float = 800.0

State = Tuple[int, Optional[str]]


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``MODES``.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: Lines preferred by the passenger (soft constraint).
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[Sequence[str]] = None,
    ) -> None:
        if mode not in MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {MODES}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.mode: str = mode
        self.max_transfers: Optional[int] = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines or [])

    def __repr__(self) -> str:
        return (
            f"PathfindingConfig(mode={self.mode!r}, "
            f"max_transfers={self.max_transfers!r}, "
            f"preferred_lines={self.preferred_lines!r})"
        )


class MinPQ:
    """Binary min-heap priority queue.

    Items are stored with a priority and an insertion counter, so equal
    priorities are served in FIFO order and items are never compared.
    Insertion and removal take O(log n) time.
    """

    def __init__(self) -> None:
        self._heap: List[Tuple[object, int, object]] = []
        self._counter = itertools.count()

    def insert(self, priority, item) -> None:
        """Insert ``item`` with the given ``priority``."""
        self._heap.append((priority, next(self._counter), item))
        self._sift_up(len(self._heap) - 1)

    def min(self):
        """Return the item with the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("MinPQ is empty")
        return self._heap[0][2]

    def del_min(self):
        """Remove and return the item with the smallest priority."""
        if not self._heap:
            raise IndexError("MinPQ is empty")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sift_down(0)
        return top[2]

    def is_empty(self) -> bool:
        """Return True if the queue has no items."""
        return not self._heap

    def size(self) -> int:
        """Return the number of items in the queue."""
        return len(self._heap)

    def __len__(self) -> int:
        return len(self._heap)

    def _less(self, i: int, j: int) -> bool:
        a, b = self._heap[i], self._heap[j]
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


def count_transfers(edges: Sequence[Edge]) -> int:
    """Count line changes between consecutive edges of a path."""
    return sum(1 for a, b in zip(edges, edges[1:]) if a.line != b.line)


class ShortestPath:
    """Dijkstra-based single-source shortest path computation.

    Args:
        graph: The network graph.
        source: Station number of the starting station.
        config: Query configuration. Defaults to ``PathfindingConfig()``.

    Attributes:
        dist_to: Maps each reached station number to the total distance in
            meters of the best path found to it.
    """

    def __init__(
        self,
        graph: Graph,
        source: int,
        config: Optional[PathfindingConfig] = None,
    ) -> None:
        if not graph.has_node(source):
            raise ValueError(f"Source station {source} is not in the graph")
        self._graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to: Dict[int, float] = {}
        self._transfers_to: Dict[int, int] = {}
        self._best_state: Dict[int, State] = {}
        self._prev: Dict[State, Optional[Tuple[State, Edge]]] = {}
        self._run()

    def _key(self, cost: float, transfers: int) -> tuple:
        """Priority key of a state according to the configured mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, cost)
        if mode == MODE_COMPREHENSIVE:
            return (cost + TRANSFER_PENALTY_METERS * transfers, cost)
        return (cost,)

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over (station, line) states."""
        preferred: Set[str] = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        start: State = (self.source, None)
        cost_of: Dict[State, float] = {start: 0.0}
        dist_of: Dict[State, float] = {start: 0.0}
        trans_of: Dict[State, int] = {start: 0}
        key_of: Dict[State, tuple] = {start: self._key(0.0, 0)}
        self._prev[start] = None

        settled: Set[State] = set()
        pq = MinPQ()
        pq.insert(key_of[start], start)

        while not pq.is_empty():
            state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            node, line = state

            # The first settled state of a station is its best state.
            if node not in self._best_state:
                self._best_state[node] = state
                self.dist_to[node] = dist_of[state]
                self._transfers_to[node] = trans_of[state]

            for edge in self._graph.adj(node):
                nxt = edge.other(node)
                new_trans = trans_of[state]
                if line is not None and edge.line != line:
                    new_trans += 1
                if max_transfers is not None and new_trans > max_transfers:
                    continue

                new_state: State = (nxt, edge.line)
                if new_state in settled:
                    continue

                penalty = 0.0
                if preferred and edge.line not in preferred:
                    penalty = PREFERENCE_PENALTY_METERS
                new_cost = cost_of[state] + edge.distance + penalty
                new_key = self._key(new_cost, new_trans)

                old_key = key_of.get(new_state)
                if old_key is None or new_key < old_key:
                    key_of[new_state] = new_key
                    cost_of[new_state] = new_cost
                    dist_of[new_state] = dist_of[state] + edge.distance
                    trans_of[new_state] = new_trans
                    self._prev[new_state] = (state, edge)
                    pq.insert(new_key, new_state)

    def has_path_to(self, target: int) -> bool:
        """Return True if ``target`` is reachable from the source."""
        return target in self._best_state

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Reconstruct the path from the source to ``target``.

        Returns:
            A tuple ``(stations, edges)`` where ``stations`` is the ordered list
            of station numbers from source to target and ``edges`` the ordered
            list of traversed edges. Both are empty if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state: Optional[State] = self._best_state[target]
        nodes: List[int] = []
        edges: List[Edge] = []
        while state is not None:
            nodes.append(state[0])
            prev = self._prev.get(state)
            if prev is None:
                break
            prev_state, edge = prev
            edges.append(edge)
            state = prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of transfers on the best path to ``target``."""
        return self._transfers_to.get(target, 0)
