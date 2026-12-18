"""Shortest-path computation on the subway graph using Dijkstra's algorithm.

The priority queue is a binary heap (``MinPQ``) giving O((V+E) log V)
complexity. Path labels are compared as tuples so the same code supports:

* ``shortest_distance``: minimise total distance in meters.
* ``least_transfer``: minimise the number of line changes, then distance.
* ``comprehensive``: minimise a composite score of distance plus a penalty per
  transfer.

Line preference adds a penalty to edges that are not on the preferred lines
(it does not forbid them). ``max_transfers`` prunes any label that would
exceed the transfer limit.
"""

import heapq
from typing import Any, Dict, List, Optional, Set, Tuple

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
SUPPORTED_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)
DEFAULT_MODE = MODE_SHORTEST_DISTANCE
DEFAULT_MAX_TRANSFERS = 10

# Composite-score penalties expressed in meter-equivalents.
TRANSFER_PENALTY_METERS = 1000.0
PREFERRED_LINE_PENALTY_METERS = 2000.0


class PathNotFoundError(Exception):
    """Raised when no path exists to the requested target station."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``SUPPORTED_MODES``.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: Line names that are preferred (may be empty).
    """

    def __init__(
        self,
        mode: str = DEFAULT_MODE,
        max_transfers: Optional[int] = DEFAULT_MAX_TRANSFERS,
        preferred_lines: Optional[List[str]] = None,
    ) -> None:
        if mode not in SUPPORTED_MODES:
            raise ValueError(f"Unsupported mode '{mode}'. Supported: {', '.join(SUPPORTED_MODES)}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must not be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines) if preferred_lines else []


class MinPQ:
    """Minimum priority queue implemented on a binary heap.

    Items are inserted with a comparable key. A sequence number breaks ties so
    items themselves never need to be comparable.
    """

    def __init__(self) -> None:
        self._heap: List[Tuple[Any, int, Any]] = []
        self._seq = 0

    def insert(self, key: Any, item: Any) -> None:
        """Insert an item with the given priority key."""
        heapq.heappush(self._heap, (key, self._seq, item))
        self._seq += 1

    def del_min(self) -> Tuple[Any, Any]:
        """Remove and return ``(key, item)`` with the smallest key."""
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._heap

    def size(self) -> int:
        """Return the number of items currently queued."""
        return len(self._heap)


class ShortestPath:
    """Single-source shortest paths over a ``Graph`` using Dijkstra's algorithm.

    After construction the search has run from ``source``. Results are read via
    ``dist_to``, ``path_with_edges`` and ``get_transfer_count``.

    Attributes:
        graph: The graph searched.
        source: Source station number.
        config: The ``PathfindingConfig`` used.
        dist_to: Mapping of reachable station number to actual distance in meters.
        edge_to: Mapping of station number to the edge used to reach it.
    """

    def __init__(self, graph: Graph, source: str, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_vertex(source):
            raise ValueError(f"Source station '{source}' is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to: Dict[str, float] = {}
        self.edge_to: Dict[str, Edge] = {}
        self._transfers: Dict[str, int] = {}
        self._scores: Dict[str, float] = {}
        self._keys: Dict[str, Tuple[float, ...]] = {}
        self._run()

    @property
    def mode(self) -> str:
        """The query mode in use."""
        return self.config.mode

    def _make_key(self, transfers: int, score: float) -> Tuple[float, ...]:
        """Build the comparable label key for the configured mode."""
        if self.config.mode == MODE_LEAST_TRANSFER:
            return (float(transfers), score)
        return (score,)

    def _run(self) -> None:
        """Execute Dijkstra's algorithm from the source station."""
        cfg = self.config
        start = self.source
        self.dist_to[start] = 0.0
        self._transfers[start] = 0
        self._scores[start] = 0.0
        self._keys[start] = self._make_key(0, 0.0)

        pq = MinPQ()
        pq.insert(self._keys[start], start)
        settled: Set[str] = set()

        while not pq.is_empty():
            _, node = pq.del_min()
            if node in settled:
                continue
            settled.add(node)
            prev_edge = self.edge_to.get(node)

            for edge in self.graph.adjacent(node):
                nxt = edge.dest
                if nxt in settled:
                    continue

                transfer = prev_edge is not None and prev_edge.line != edge.line
                new_transfers = self._transfers[node] + (1 if transfer else 0)
                if cfg.max_transfers is not None and new_transfers > cfg.max_transfers:
                    continue

                penalty = 0.0
                if cfg.preferred_lines and edge.line not in cfg.preferred_lines:
                    penalty += PREFERRED_LINE_PENALTY_METERS
                if transfer and cfg.mode == MODE_COMPREHENSIVE:
                    penalty += TRANSFER_PENALTY_METERS

                new_score = self._scores[node] + edge.distance + penalty
                new_key = self._make_key(new_transfers, new_score)
                if nxt not in self._keys or new_key < self._keys[nxt]:
                    self._keys[nxt] = new_key
                    self._scores[nxt] = new_score
                    self._transfers[nxt] = new_transfers
                    self.dist_to[nxt] = self.dist_to[node] + edge.distance
                    self.edge_to[nxt] = edge
                    pq.insert(new_key, nxt)

    def has_path_to(self, target: str) -> bool:
        """Return True if ``target`` is reachable from the source."""
        return target == self.source or target in self.edge_to

    def path_with_edges(self, target: str) -> Tuple[List[str], List[Edge]]:
        """Return the shortest path from the source to ``target``.

        Returns:
            A tuple ``(stations, edges)`` in source-to-target order. ``stations``
            starts with the source and ends with ``target``. ``edges[i]`` goes
            from ``stations[i]`` to ``stations[i + 1]``.

        Raises:
            PathNotFoundError: If the target is unreachable.
        """
        if not self.has_path_to(target):
            raise PathNotFoundError(f"No path from '{self.source}' to '{target}'")
        stations: List[str] = []
        edges: List[Edge] = []
        current = target
        while current != self.source:
            edge = self.edge_to[current]
            stations.append(current)
            edges.append(edge)
            current = edge.source
        stations.append(self.source)
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target: str) -> int:
        """Return the number of line changes along the path to ``target``.

        Raises:
            PathNotFoundError: If the target is unreachable.
        """
        if not self.has_path_to(target):
            raise PathNotFoundError(f"No path from '{self.source}' to '{target}'")
        return self._transfers.get(target, 0)
