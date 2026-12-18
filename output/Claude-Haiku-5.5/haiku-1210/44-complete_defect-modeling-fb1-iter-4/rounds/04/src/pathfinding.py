"""Shortest path computation based on Dijkstra's algorithm with a binary-heap priority queue.

Search is performed over labelled states ``(station, arrival_line, transfers_so_far)`` so that
transfer limits and line-change accounting are exact. Edge costs are non-negative, so the
label-setting Dijkstra variant is correct.

This module has no runtime dependency on other project modules; it only uses the
duck-typed ``Graph`` / ``Edge`` objects from ``models``.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Set, Tuple

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Extra cost (in equivalent meters) of one transfer, used by the comprehensive mode.
TRANSFER_PENALTY_METERS = 500.0
# Extra cost added per edge that is not on a preferred line (only when preferences are set).
PREFERENCE_PENALTY_METERS = 300.0

State = Tuple[str, Optional[str], int]

_NOT_SET = object()


class PathNotFoundError(ValueError):
    """Raised when no path satisfies the query constraints."""


class PathfindingConfig:
    """Configuration of a path query."""

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[List[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"unsupported mode {mode!r}; choose from {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines or [])


class MinPQ:
    """Min priority queue implemented as a binary heap.

    ``insert(key)`` stores a single comparable key (which is also the item), while
    ``insert(priority, item)`` stores an item under an explicit priority.
    ``del_min()`` and ``min()`` return the item with the smallest priority.
    ``size`` and ``capacity`` report the number of items and the allocated slots.
    """

    def __init__(self, initial_capacity: int = 16) -> None:
        self._capacity = max(1, int(initial_capacity))
        self._heap: List[Tuple[Any, Any]] = []

    @property
    def size(self) -> int:
        """Number of items currently in the queue."""
        return len(self._heap)

    @property
    def capacity(self) -> int:
        """Number of allocated slots."""
        return self._capacity

    def __len__(self) -> int:
        return len(self._heap)

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._heap

    def insert(self, priority: Any, item: Any = _NOT_SET) -> None:
        """Insert an item.

        With one argument the key is used both as priority and as item.
        With two arguments the first is the priority and the second the item.
        """
        if item is _NOT_SET:
            item = priority
        self._heap.append((priority, item))
        self._sift_up(len(self._heap) - 1)
        while self._capacity < len(self._heap):
            self._capacity *= 2

    def min(self) -> Any:
        """Return the item with the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][1]

    def del_min(self) -> Any:
        """Remove and return the item with the smallest priority."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sift_down(0)
        return top[1]

    def _sift_up(self, index: int) -> None:
        heap = self._heap
        while index > 0:
            parent = (index - 1) // 2
            if heap[index][0] < heap[parent][0]:
                heap[index], heap[parent] = heap[parent], heap[index]
                index = parent
            else:
                break

    def _sift_down(self, index: int) -> None:
        heap = self._heap
        n = len(heap)
        while True:
            left = 2 * index + 1
            right = left + 1
            smallest = index
            if left < n and heap[left][0] < heap[smallest][0]:
                smallest = left
            if right < n and heap[right][0] < heap[smallest][0]:
                smallest = right
            if smallest == index:
                break
            heap[index], heap[smallest] = heap[smallest], heap[index]
            index = smallest


class ShortestPath:
    """Dijkstra shortest path computation from a source station.

    After construction, the following are available:

    * ``dist_to``: station number -> actual travelled distance (meters) of the best label;
      every graph station is present, unreachable stations map to ``math.inf``.
    * ``cost_to``: station number -> optimisation cost (distance plus penalties).
    * ``path_with_edges(target)``: station numbers and edges of the best path.
    * ``get_transfer_count(target)``: number of line changes along the best path.
    """

    def __init__(self, graph: Any, source: str, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_node(source):
            raise ValueError(f"unknown source station {source!r}")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to: Dict[str, float] = {node: math.inf for node in graph.nodes()}
        self.cost_to: Dict[str, float] = {node: math.inf for node in graph.nodes()}
        self.edge_to: Dict[State, Tuple[State, Any]] = {}
        self._best_state: Dict[str, State] = {}
        self._run()

    def _key(self, weighted_distance: float, transfers: int) -> Tuple[float, ...]:
        """Priority key for a label according to the configured mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, weighted_distance)
        if mode == MODE_COMPREHENSIVE:
            return (weighted_distance + transfers * TRANSFER_PENALTY_METERS,)
        return (weighted_distance,)

    def _run(self) -> None:
        start: State = (self.source, None, 0)
        start_key = self._key(0.0, 0)
        # label: state -> (key, weighted_distance, actual_distance, transfers)
        labels: Dict[State, Tuple[Tuple[float, ...], float, float, int]] = {
            start: (start_key, 0.0, 0.0, 0)
        }
        queue = MinPQ()
        queue.insert(start_key, start)
        done: Set[State] = set()
        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        while not queue.is_empty():
            state = queue.del_min()
            if state in done:
                continue
            done.add(state)
            node, line, transfers = state
            _, weighted, actual, _ = labels[state]

            for edge in self.graph.adjacent_edges(node):
                nxt = edge.other_end(node)
                new_transfers = transfers + (1 if line is not None and edge.line != line else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                next_state: State = (nxt, edge.line, new_transfers)
                if next_state in done:
                    continue
                penalty = PREFERENCE_PENALTY_METERS if preferred and edge.line not in preferred else 0.0
                new_weighted = weighted + edge.distance + penalty
                new_actual = actual + edge.distance
                new_key = self._key(new_weighted, new_transfers)
                old = labels.get(next_state)
                if old is None or new_key < old[0]:
                    labels[next_state] = (new_key, new_weighted, new_actual, new_transfers)
                    self.edge_to[next_state] = (state, edge)
                    queue.insert(new_key, next_state)

        # Pick the best label per station (start state wins ties because it is inserted first).
        best_key: Dict[str, Tuple[float, ...]] = {}
        for state, (key, weighted, actual, _) in labels.items():
            node = state[0]
            if node not in best_key or key < best_key[node]:
                best_key[node] = key
                self._best_state[node] = state
                self.dist_to[node] = actual
                self.cost_to[node] = weighted

    def has_path(self, target: str) -> bool:
        """Return True if the target station is reachable under the constraints."""
        return target in self._best_state

    def has_path_to(self, target: str) -> bool:
        """Alias of :meth:`has_path`."""
        return self.has_path(target)

    def path_with_edges(self, target: str) -> Tuple[List[str], List[Any]]:
        """Return ``(station numbers, edges)`` of the best path from source to target."""
        if target not in self._best_state:
            raise PathNotFoundError(f"no path to station {target!r}")
        start: State = (self.source, None, 0)
        state = self._best_state[target]
        nodes = [state[0]]
        edges: List[Any] = []
        while state != start:
            prev, edge = self.edge_to[state]
            edges.append(edge)
            nodes.append(prev[0])
            state = prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: str) -> int:
        """Return the number of line changes along the best path to ``target``."""
        _, edges = self.path_with_edges(target)
        return sum(1 for prev, cur in zip(edges, edges[1:]) if prev.line != cur.line)
