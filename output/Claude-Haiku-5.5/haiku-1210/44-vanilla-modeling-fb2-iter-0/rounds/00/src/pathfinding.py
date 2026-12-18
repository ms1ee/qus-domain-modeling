"""Dijkstra shortest-path search over the subway network.

Search states are ``(station, arriving line)`` pairs so that line changes
(transfers) can be counted and penalised. Costs are compared as tuples
``(primary, secondary)``, which lets the same Dijkstra loop serve all modes:

- ``shortest_distance``: minimise total distance.
- ``least_transfer``: minimise the number of transfers, then distance.
- ``comprehensive``: minimise distance plus a fixed penalty per transfer.

The priority queue is a binary heap (``MinPQ``), giving O((V+E) log V)
behaviour on the station graph (lazy deletion instead of decrease-key).
"""

import heapq
import itertools
import math
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# One transfer is roughly 5 minutes; at 1.5 minutes/km this equals about 3.33 km.
TRANSFER_PENALTY_METERS = 3333.0
# Extra cost added to each ride on a line that is not in the preference list.
LINE_PREFERENCE_PENALTY_METERS = 1000.0


class PathNotFoundError(Exception):
    """Raised when no route satisfies the query constraints."""


class MinPQ:
    """Binary-heap min priority queue.

    Items are stored with a monotonically increasing counter so that equal keys
    never compare the items themselves.
    """

    def __init__(self) -> None:
        self._heap: List[Tuple[Any, int, Any]] = []
        self._counter = itertools.count()

    def insert(self, key: Any, item: Any) -> None:
        """Insert an item with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self) -> Tuple[Any, Any]:
        """Remove and return ``(key, item)`` with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self) -> Any:
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self) -> bool:
        """Return True if the queue has no items."""
        return not self._heap

    @property
    def size(self) -> int:
        """Number of items in the queue."""
        return len(self._heap)

    def __len__(self) -> int:
        return len(self._heap)


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum number of transfers allowed, or None for no limit.
        preferred_lines: Lines to prefer; rides on other lines are penalised.
            An empty list means no preference.
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[Iterable[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers cannot be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines or [])


class _Label:
    """A settled or tentative search state with its cumulative costs."""

    __slots__ = ("node", "line", "primary", "secondary", "distance", "transfers", "prev", "edge")

    def __init__(
        self,
        node: int,
        line: Optional[str],
        primary: float,
        secondary: float,
        distance: float,
        transfers: int,
        prev: Optional["_Label"],
        edge: Optional[Edge],
    ) -> None:
        self.node = node
        self.line = line
        self.primary = primary
        self.secondary = secondary
        self.distance = distance
        self.transfers = transfers
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Single-source shortest paths computed with Dijkstra's algorithm.

    Attributes:
        dist_to: Maps each reachable station number to the actual travelled
            distance (meters) of its best path from the source.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_node(source):
            raise KeyError(f"unknown source node {source}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to: Dict[int, float] = {}
        self._best: Dict[int, _Label] = {}
        self._preferred: Set[str] = set(self.config.preferred_lines)
        self._run()

    def _line_penalty(self, line: str) -> float:
        """Penalty applied to a ride on ``line`` according to the line preference."""
        if not self._preferred or line in self._preferred:
            return 0.0
        return LINE_PREFERENCE_PENALTY_METERS

    def _increments(self, edge: Edge, transfer: bool, penalty: float) -> Tuple[float, float]:
        """Return the cost increments ``(primary, secondary)`` for traversing ``edge``."""
        distance = float(edge.distance)
        transfer_flag = 1.0 if transfer else 0.0
        mode = self.config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            return distance + penalty, distance
        if mode == MODE_LEAST_TRANSFER:
            return transfer_flag, distance + penalty
        # comprehensive
        return distance + penalty + transfer_flag * TRANSFER_PENALTY_METERS, distance

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over (station, line) states."""
        max_transfers = self.config.max_transfers
        start = _Label(self.source, None, 0.0, 0.0, 0.0, 0, None, None)

        pq = MinPQ()
        pq.insert((0.0, 0.0), start)
        labels: Dict[Tuple[int, Optional[str]], _Label] = {(self.source, None): start}
        settled: Set[Tuple[int, Optional[str]]] = set()

        while not pq.is_empty():
            _, label = pq.del_min()
            key = (label.node, label.line)
            if key in settled:
                continue
            settled.add(key)

            # The first settled state of a station is its best state.
            if label.node not in self._best:
                self._best[label.node] = label
                self.dist_to[label.node] = label.distance

            for edge in self.graph.adj(label.node):
                nxt = edge.other(label.node)
                transfer = label.line is not None and label.line != edge.line
                transfers = label.transfers + (1 if transfer else 0)
                if max_transfers is not None and transfers > max_transfers:
                    continue

                new_key = (nxt, edge.line)
                if new_key in settled:
                    continue

                inc_primary, inc_secondary = self._increments(edge, transfer, self._line_penalty(edge.line))
                new_primary = label.primary + inc_primary
                new_secondary = label.secondary + inc_secondary

                old = labels.get(new_key)
                if old is not None and (old.primary, old.secondary) <= (new_primary, new_secondary):
                    continue

                new_label = _Label(
                    nxt,
                    edge.line,
                    new_primary,
                    new_secondary,
                    label.distance + edge.distance,
                    transfers,
                    label,
                    edge,
                )
                labels[new_key] = new_label
                pq.insert((new_primary, new_secondary), new_label)

    def has_path_to(self, target: int) -> bool:
        """Return True if ``target`` is reachable under the query constraints."""
        return target in self._best

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return the station sequence and edge sequence from the source to ``target``.

        Returns ``([], [])`` if the target is unreachable.
        """
        label = self._best.get(target)
        if label is None:
            return [], []
        nodes: List[int] = []
        edges: List[Edge] = []
        current = label
        while current.prev is not None:
            nodes.append(current.node)
            edges.append(current.edge)
            current = current.prev
        nodes.append(current.node)
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the path to ``target`` (0 if unreachable)."""
        label = self._best.get(target)
        return label.transfers if label is not None else 0

    def get_distance(self, target: int) -> float:
        """Return the travelled distance in meters to ``target``, or infinity if unreachable."""
        return self.dist_to.get(target, math.inf)
