"""Shortest path computation on the subway graph.

The search is Dijkstra's algorithm executed over states ``(station, line)``
so that line changes (transfers) can be counted and constrained. A binary
heap based priority queue (``MinPQ``) provides O((V+E) log V) behaviour.

Modes:
    shortest_distance  minimise total distance (ties broken by fewer transfers)
    least_transfer     minimise transfers (ties broken by distance)
    comprehensive      minimise distance plus a penalty per transfer
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Set, Tuple

from models import Edge, Graph, line_key
from pathfinding_config import PathfindingConfig

MODES = ("shortest_distance", "least_transfer", "comprehensive")
TRANSFER_PENALTY_M = 500
PREFERENCE_PENALTY_M = 300

State = Tuple[int, Optional[str]]


class MinPQ:
    """Binary min-heap priority queue.

    Items are stored with their keys and an insertion counter so that items
    never need to be compared and equal keys are served in FIFO order.
    """

    def __init__(self) -> None:
        self._heap: List[Tuple[Any, int, Any]] = []
        self._counter = 0

    def __len__(self) -> int:
        return len(self._heap)

    def is_empty(self) -> bool:
        """Return True if the queue has no items."""
        return not self._heap

    def size(self) -> int:
        """Return the number of items in the queue."""
        return len(self._heap)

    def insert(self, key: Any, item: Any) -> None:
        """Insert an item with the given priority key."""
        self._heap.append((key, self._counter, item))
        self._counter += 1
        self._sift_up(len(self._heap) - 1)

    def min_key(self) -> Any:
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def del_min(self) -> Tuple[Any, Any]:
        """Remove and return ``(key, item)`` with the smallest key."""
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

    def _sift_up(self, index: int) -> None:
        while index > 0:
            parent = (index - 1) // 2
            if not self._less(index, parent):
                break
            self._swap(index, parent)
            index = parent

    def _sift_down(self, index: int) -> None:
        size = len(self._heap)
        while True:
            left = 2 * index + 1
            right = left + 1
            smallest = index
            if left < size and self._less(left, smallest):
                smallest = left
            if right < size and self._less(right, smallest):
                smallest = right
            if smallest == index:
                break
            self._swap(index, smallest)
            index = smallest


class _Label:
    """Best known cost of reaching a state, with back-pointers."""

    __slots__ = ("key", "penalized", "distance", "transfers", "prev", "edge")

    def __init__(
        self,
        key: Tuple[Any, Any],
        penalized: int,
        distance: int,
        transfers: int,
        prev: Optional[State],
        edge: Optional[Edge],
    ) -> None:
        self.key = key
        self.penalized = penalized
        self.distance = distance
        self.transfers = transfers
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Single-source optimal path computation using Dijkstra's algorithm.

    Attributes:
        dist_to: Real travelled distance (meters) to every reachable station
            number on the optimal path found for the configured mode.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        """Run the search from ``source``.

        Args:
            graph: The weighted undirected subway graph.
            source: Station number of the starting station.
            config: Query configuration (mode, transfer limit, line preference).

        Raises:
            ValueError: If the source is unknown or the configuration is invalid.
        """
        if not graph.has_vertex(source):
            raise ValueError("unknown source station number: %s" % source)
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        if self.config.mode not in MODES:
            raise ValueError("unsupported mode '%s'" % self.config.mode)
        if self.config.max_transfers is not None and self.config.max_transfers < 0:
            raise ValueError("max_transfers must not be negative")
        self._preferred: Set[str] = {line_key(line) for line in self.config.preferred_lines}
        self.dist_to: Dict[int, int] = {}
        self._labels: Dict[State, _Label] = {}
        self._best: Dict[int, State] = {}
        self._run()

    def _key(self, penalized: int, transfers: int) -> Tuple[Any, Any]:
        """Build the priority key for a label according to the mode.

        Every component is non-decreasing along a path, which keeps Dijkstra's
        algorithm correct for these lexicographic costs.
        """
        mode = self.config.mode
        if mode == "least_transfer":
            return (transfers, penalized)
        if mode == "comprehensive":
            return (penalized + TRANSFER_PENALTY_M * transfers, transfers)
        return (penalized, transfers)

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over (station, line) states."""
        max_transfers = self.config.max_transfers
        start: State = (self.source, None)
        self._labels[start] = _Label(self._key(0, 0), 0, 0, 0, None, None)

        queue = MinPQ()
        queue.insert(self._labels[start].key, start)
        finalized: Set[State] = set()

        while not queue.is_empty():
            _, state = queue.del_min()
            if state in finalized:
                continue
            finalized.add(state)
            vertex, line_in = state
            label = self._labels[state]

            for edge in self.graph.adj(vertex):
                nxt = edge.other(vertex)
                line = line_key(edge.line)
                transfers = label.transfers
                if line_in is not None and line != line_in:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue
                next_state: State = (nxt, line)
                if next_state in finalized:
                    continue
                penalty = 0
                if self._preferred and line not in self._preferred:
                    penalty = PREFERENCE_PENALTY_M
                penalized = label.penalized + edge.distance + penalty
                key = self._key(penalized, transfers)
                existing = self._labels.get(next_state)
                if existing is None or key < existing.key:
                    self._labels[next_state] = _Label(
                        key, penalized, label.distance + edge.distance, transfers, state, edge
                    )
                    queue.insert(key, next_state)

        # Choose the best state for every station.
        for state, label in self._labels.items():
            vertex = state[0]
            if vertex == self.source:
                continue
            current = self._best.get(vertex)
            if current is None or label.key < self._labels[current].key:
                self._best[vertex] = state
        self._best[self.source] = start

        for vertex, state in self._best.items():
            self.dist_to[vertex] = self._labels[state].distance

    def has_path_to(self, target: int) -> bool:
        """Return True if ``target`` is reachable under the configuration."""
        return target in self._best

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return the station numbers and edges of the optimal path to ``target``.

        Returns:
            ``(stations, edges)`` where ``stations`` starts with the source and
            ends with the target, and ``edges`` has one fewer element. If the
            target is unreachable both lists are empty.
        """
        if target not in self._best:
            return [], []
        vertices: List[int] = []
        edges: List[Edge] = []
        state = self._best[target]
        while True:
            label = self._labels[state]
            vertices.append(state[0])
            if label.prev is None:
                break
            edges.append(label.edge)  # type: ignore[arg-type]
            state = label.prev
        vertices.reverse()
        edges.reverse()
        return vertices, edges

    def path_to(self, target: int) -> List[int]:
        """Return only the station numbers of the optimal path to ``target``."""
        return self.path_with_edges(target)[0]

    def distance_to(self, target: int) -> float:
        """Return the distance to ``target`` in meters, or infinity if unreachable."""
        return self.dist_to.get(target, math.inf)

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the path to ``target``.

        Returns 0 if the target is unreachable (use ``has_path_to`` to check).
        """
        if target not in self._best:
            return 0
        return self._labels[self._best[target]].transfers
