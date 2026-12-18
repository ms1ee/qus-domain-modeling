"""Path calculation: priority queue, pathfinding configuration and Dijkstra search.

Dijkstra is run over labels ``(station, line of arrival)`` so that transfers
between lines at interchange stations can be counted and constrained. The
priority queue is an indexed binary heap, giving O((V+E) log V) behaviour.
"""

import math
from typing import Dict, List, Optional, Tuple

from .models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Cost added per transfer in least_transfer mode. Large enough that the number
# of transfers dominates the total distance.
TRANSFER_COST_LEAST_TRANSFER = 1e9
# Equivalent distance penalty (meters) per transfer in comprehensive mode.
TRANSFER_PENALTY_COMPREHENSIVE_M = 1000.0
# Penalty (meters) added to edges that are not on a preferred line.
LINE_PREFERENCE_PENALTY_M = 500.0


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: Lines given preference (edges on other lines are penalized).
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[List[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode '{mode}'; expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines) if preferred_lines else []

    def __repr__(self) -> str:
        return (
            f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
            f"preferred_lines={self.preferred_lines!r})"
        )


class MinPQ:
    """Indexed minimum priority queue implemented as a binary heap.

    Items are hashable identifiers (e.g. label indices). Supports insert,
    decrease_key, del_min and membership tests, all in O(log n) except lookups.
    """

    def __init__(self) -> None:
        self._items: List[int] = []
        self._keys: List[float] = []
        self._pos: Dict[int, int] = {}

    @property
    def size(self) -> int:
        """Number of items currently in the queue."""
        return len(self._items)

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._items

    def contains(self, item: int) -> bool:
        """Return True if ``item`` is currently queued."""
        return item in self._pos

    def insert(self, item: int, priority: float) -> None:
        """Insert a new item with the given priority."""
        if item in self._pos:
            raise ValueError(f"Item {item} is already in the queue")
        self._items.append(item)
        self._keys.append(priority)
        self._pos[item] = len(self._items) - 1
        self._sift_up(len(self._items) - 1)

    def decrease_key(self, item: int, priority: float) -> None:
        """Lower the priority of an item already in the queue."""
        k = self._pos[item]
        if priority > self._keys[k]:
            raise ValueError("New priority must not be greater than the current priority")
        self._keys[k] = priority
        self._sift_up(k)

    def min_item(self) -> Tuple[int, float]:
        """Return (item, priority) of the minimum without removing it."""
        if not self._items:
            raise IndexError("Priority queue is empty")
        return self._items[0], self._keys[0]

    def del_min(self) -> int:
        """Remove and return the item with the smallest priority."""
        if not self._items:
            raise IndexError("Priority queue is empty")
        item = self._items[0]
        last = len(self._items) - 1
        self._swap(0, last)
        self._items.pop()
        self._keys.pop()
        del self._pos[item]
        if self._items:
            self._sift_down(0)
        return item

    def _less(self, i: int, j: int) -> bool:
        return self._keys[i] < self._keys[j]

    def _swap(self, i: int, j: int) -> None:
        self._items[i], self._items[j] = self._items[j], self._items[i]
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._pos[self._items[i]] = i
        self._pos[self._items[j]] = j

    def _sift_up(self, k: int) -> None:
        while k > 0:
            parent = (k - 1) // 2
            if self._less(k, parent):
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sift_down(self, k: int) -> None:
        n = len(self._items)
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


class _Label:
    """Search label for a (station, arriving line) state."""

    __slots__ = ("station", "line", "cost", "distance", "transfers", "prev", "edge")

    def __init__(
        self,
        station: int,
        line: Optional[str],
        cost: float,
        distance: float,
        transfers: int,
        prev: Optional[int],
        edge: Optional[Edge],
    ) -> None:
        self.station = station
        self.line = line
        self.cost = cost
        self.distance = distance
        self.transfers = transfers
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Dijkstra-based path computation from a single source station.

    Attributes:
        dist_to: Mapping station number -> travelled distance (meters) of the best path.
        algorithm: Name of the algorithm used.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_vertex(source):
            raise ValueError(f"Unknown source station number: {source}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.algorithm = "Dijkstra"
        self.dist_to: Dict[int, float] = {}
        self._labels: List[_Label] = []
        self._best: Dict[int, int] = {}
        self._run()

    def _step_cost(self, edge: Edge, transfer: bool) -> float:
        """Cost of traversing ``edge`` under the configured mode and preferences."""
        cost = float(edge.weight)
        if transfer:
            if self.config.mode == MODE_LEAST_TRANSFER:
                cost += TRANSFER_COST_LEAST_TRANSFER
            elif self.config.mode == MODE_COMPREHENSIVE:
                cost += TRANSFER_PENALTY_COMPREHENSIVE_M
        preferred = self.config.preferred_lines
        if preferred and edge.line not in preferred:
            cost += LINE_PREFERENCE_PENALTY_M
        return cost

    def _run(self) -> None:
        """Execute Dijkstra's algorithm with the indexed priority queue."""
        labels = self._labels
        ids: Dict[Tuple[int, Optional[str]], int] = {}
        pq = MinPQ()
        labels.append(_Label(self.source, None, 0.0, 0.0, 0, None, None))
        ids[(self.source, None)] = 0
        pq.insert(0, 0.0)
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            idx = pq.del_min()
            label = labels[idx]
            # The first label popped for a station is its optimal label.
            if label.station not in self._best:
                self._best[label.station] = idx
                self.dist_to[label.station] = label.distance

            for edge in self.graph.adjacent(label.station):
                nxt = edge.other(label.station)
                transfer = label.line is not None and label.line != edge.line
                transfers = label.transfers + (1 if transfer else 0)
                if max_transfers is not None and transfers > max_transfers:
                    continue
                new_cost = label.cost + self._step_cost(edge, transfer)
                key = (nxt, edge.line)
                j = ids.get(key)
                if j is None:
                    labels.append(_Label(nxt, edge.line, math.inf, math.inf, 0, None, None))
                    j = len(labels) - 1
                    ids[key] = j
                cur = labels[j]
                if new_cost < cur.cost:
                    cur.cost = new_cost
                    cur.distance = label.distance + edge.weight
                    cur.transfers = transfers
                    cur.prev = idx
                    cur.edge = edge
                    if pq.contains(j):
                        pq.decrease_key(j, new_cost)
                    else:
                        pq.insert(j, new_cost)

    def has_path(self, target: int) -> bool:
        """Return True if ``target`` is reachable under the current configuration."""
        return target in self._best

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return the station numbers and edges of the best path to ``target``.

        Returns ``([], [])`` if the target is unreachable. For the source itself,
        returns ``([source], [])``.
        """
        idx = self._best.get(target)
        if idx is None:
            return [], []
        stations: List[int] = []
        edges: List[Edge] = []
        label = self._labels[idx]
        while label.prev is not None:
            stations.append(label.station)
            edges.append(label.edge)
            label = self._labels[label.prev]
        stations.append(label.station)
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target: int) -> int:
        """Number of line changes on the best path to ``target`` (0 if unreachable)."""
        idx = self._best.get(target)
        if idx is None:
            return 0
        return self._labels[idx].transfers
