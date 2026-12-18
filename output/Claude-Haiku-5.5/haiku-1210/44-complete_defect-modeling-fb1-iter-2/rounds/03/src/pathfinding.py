"""Path computation for the Beijing Subway network.

Implements a binary-heap priority queue (``MinPQ``) and Dijkstra's shortest
path algorithm (``ShortestPath``). The search runs over states of the form
``(station, line, transfers)`` so that line changes (transfers) can be counted,
limited, and optimised. Complexity is O((V+E) log V) for the state graph.

Line preference is applied as a tie-breaker: the primary cost (real distance,
transfers, or the comprehensive score) is always optimised first, and among
equally good routes the one using more preferred-line segments wins.
"""

from typing import Dict, List, Optional, Tuple

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

#: Equivalent distance penalty (meters) per transfer in comprehensive mode.
TRANSFER_PENALTY_M = 1000.0
#: Hard upper bound on transfers explored when no maximum is configured.
DEFAULT_TRANSFER_CAP = 12


class MinPQ:
    """Min-priority queue implemented as a binary heap.

    Items are ordered by key; ties are broken by insertion order so that
    the queue behaves deterministically. ``insert(key)`` stores the key as
    the item; ``insert(key, value)`` stores ``value`` as the item.
    """

    def __init__(self) -> None:
        self._heap: List[Tuple] = []
        self._seq = 0

    def __len__(self) -> int:
        return len(self._heap)

    def size(self) -> int:
        """Number of items in the queue."""
        return len(self._heap)

    def is_empty(self) -> bool:
        """Return True if the queue has no entries."""
        return not self._heap

    def insert(self, key, value=None) -> None:
        """Insert an item with the given priority key."""
        item = key if value is None else value
        self._heap.append((key, self._seq, item))
        self._seq += 1
        self._swim(len(self._heap) - 1)

    def min(self):
        """Return the item with the smallest key without removing it."""
        if not self._heap:
            raise IndexError("MinPQ is empty")
        return self._heap[0][2]

    def del_min(self):
        """Remove and return the item with the smallest key."""
        return self._pop_entry()[1]

    def _pop_entry(self):
        """Remove the smallest entry and return ``(key, item)``."""
        if not self._heap:
            raise IndexError("MinPQ is empty")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sink(0)
        return top[0], top[2]

    def _less(self, i: int, j: int) -> bool:
        return self._heap[i][:2] < self._heap[j][:2]

    def _swap(self, i: int, j: int) -> None:
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]

    def _swim(self, k: int) -> None:
        while k > 0:
            parent = (k - 1) // 2
            if not self._less(k, parent):
                break
            self._swap(k, parent)
            k = parent

    def _sink(self, k: int) -> None:
        n = len(self._heap)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._less(child + 1, child):
                child += 1
            if not self._less(child, k):
                break
            self._swap(k, child)
            k = child


class PathfindingConfig:
    """Query configuration for path computation.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum allowed transfers, or None for unlimited.
        preferred_lines: Lines to prefer when routes are otherwise equal.
    """

    def __init__(self, mode: str = MODE_SHORTEST_DISTANCE,
                 max_transfers: Optional[int] = None,
                 preferred_lines: Optional[List[str]] = None) -> None:
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])
        self.validate()

    def validate(self) -> None:
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{self.mode}'; expected one of {VALID_MODES}")
        if self.max_transfers is not None:
            if isinstance(self.max_transfers, bool) or not isinstance(self.max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if self.max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")


class DistanceMap(dict):
    """Dictionary of station number -> distance in meters.

    Unreachable stations report ``float('inf')`` when indexed, following the
    usual Dijkstra convention, while membership tests only reflect reachable
    stations.
    """

    def __missing__(self, key):
        return float("inf")


class _Label:
    """Best known cost information for one search state."""

    __slots__ = ("key", "distance", "transfers", "penalty", "prev", "edge")

    def __init__(self, key, distance: float, transfers: int, penalty: float,
                 prev, edge: Optional[Edge]) -> None:
        self.key = key
        self.distance = distance
        self.transfers = transfers
        self.penalty = penalty
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Dijkstra-based path computation from a source station.

    Attributes:
        dist_to: Mapping station number -> real travelled distance (meters)
            of the best route found to that station. Unreachable stations
            index to infinity.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_vertex(source):
            raise ValueError(f"Unknown source station number {source}")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.config.validate()
        self.dist_to: DistanceMap = DistanceMap()
        self._labels: Dict[Tuple, _Label] = {}
        self._best_state: Dict[int, Tuple] = {}
        self._run()

    # ------------------------------------------------------------------
    # Core algorithm
    # ------------------------------------------------------------------
    def _cap(self) -> int:
        if self.config.max_transfers is not None:
            return self.config.max_transfers
        return DEFAULT_TRANSFER_CAP

    def _make_key(self, distance: float, transfers: int, penalty: float):
        """Build the comparable cost key for the configured mode.

        The preference penalty only breaks ties, so the primary objective
        (real distance, transfers, or comprehensive score) is never distorted.
        """
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, distance, penalty)
        if mode == MODE_COMPREHENSIVE:
            return (distance + TRANSFER_PENALTY_M * transfers, penalty, distance)
        return (distance, penalty, transfers)

    def _run(self) -> None:
        cap = self._cap()
        preferred = set(self.config.preferred_lines)

        start_state = (self.source, None, 0)
        start_key = self._make_key(0.0, 0, 0.0)
        self._labels[start_state] = _Label(start_key, 0.0, 0, 0.0, None, None)

        pq = MinPQ()
        pq.insert(start_key, start_state)
        settled = set()

        while not pq.is_empty():
            _, state = pq._pop_entry()
            if state in settled:
                continue
            settled.add(state)
            vertex, prev_line, _ = state
            label = self._labels[state]

            for edge in self.graph.neighbors(vertex):
                nxt = edge.other(vertex)
                switch = prev_line is not None and edge.line != prev_line
                transfers = label.transfers + (1 if switch else 0)
                if transfers > cap:
                    continue
                distance = label.distance + edge.weight
                penalty = label.penalty
                if preferred and edge.line not in preferred:
                    penalty += 1
                next_state = (nxt, edge.line, transfers)
                if next_state in settled:
                    continue
                key = self._make_key(distance, transfers, penalty)
                existing = self._labels.get(next_state)
                if existing is None or key < existing.key:
                    self._labels[next_state] = _Label(key, distance, transfers,
                                                      penalty, state, edge)
                    pq.insert(key, next_state)

        # Select the best state for every reached station.
        for state, label in self._labels.items():
            vertex = state[0]
            best = self._best_state.get(vertex)
            if best is None or label.key < self._labels[best].key:
                self._best_state[vertex] = state
        for vertex, state in self._best_state.items():
            self.dist_to[vertex] = self._labels[state].distance

    # ------------------------------------------------------------------
    # Query interface
    # ------------------------------------------------------------------
    def has_path(self, target: int) -> bool:
        """Return True if ``target`` is reachable from the source."""
        return target in self._best_state

    def distance_to(self, target: int) -> float:
        """Distance in meters to ``target``, or infinity if unreachable."""
        return self.dist_to[target]

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return the station numbers and edges of the path from source to target.

        Returns:
            ``(stations, edges)`` where ``stations`` starts with the source and
            ends with the target, and ``edges`` has one fewer element. Both are
            empty if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        stations: List[int] = []
        edges: List[Edge] = []
        while state is not None:
            label = self._labels[state]
            stations.append(state[0])
            if label.edge is not None:
                edges.append(label.edge)
            state = label.prev
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target: int) -> int:
        """Number of line changes on the best path to ``target``.

        Returns:
            The transfer count, or -1 if the target is unreachable.
        """
        if target not in self._best_state:
            return -1
        return self._labels[self._best_state[target]].transfers
