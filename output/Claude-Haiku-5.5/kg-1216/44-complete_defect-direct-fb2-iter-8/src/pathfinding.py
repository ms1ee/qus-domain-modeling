"""Shortest path computation.

Implements Dijkstra's algorithm on a state graph whose states are pairs
``(station number, line of the last segment)``. Using the line in the state
allows exact counting of transfers while still computing optimal paths.

Time complexity: O((V + E) log V) with the binary-heap priority queue ``MinPQ``.
"""
from __future__ import annotations

from typing import Optional

try:
    from .models import Edge, Graph
except ImportError:  # imported as a top-level module with src/ on sys.path
    from models import Edge, Graph

# Equivalent distance (meters) assigned to each transfer in "comprehensive" mode.
TRANSFER_PENALTY_M = 1000
# Equivalent distance (meters) assigned to each segment not on a preferred line.
PREFERENCE_PENALTY_M = 500

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")

State = tuple  # (station number, Optional[line name])


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
            - "shortest_distance": minimise total distance.
            - "least_transfer": minimise transfers, then distance.
            - "comprehensive": weighted sum of distance, transfers and preferences.
        max_transfers: Maximum number of allowed transfers, or None for no limit.
        preferred_lines: Lines the passenger prefers (segments on other lines
            are penalised as a tie-breaker).
    """

    def __init__(
        self,
        mode: str = "shortest_distance",
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[list[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"unsupported mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: list[str] = list(preferred_lines or [])

    def __repr__(self) -> str:
        return (
            f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
            f"preferred_lines={self.preferred_lines!r})"
        )


class MinPQ:
    """Min priority queue implemented as an array-based binary heap.

    Items are stored as (key, item) pairs; only keys are compared.
    """

    def __init__(self) -> None:
        self._heap: list[tuple] = []

    def insert(self, key, item) -> None:
        """Insert an item with a comparable key. O(log n)."""
        self._heap.append((key, item))
        self._swim(len(self._heap) - 1)

    def del_min(self) -> tuple:
        """Remove and return the (key, item) pair with the smallest key. O(log n)."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sink(0)
        return top

    def min(self) -> tuple:
        """Return the smallest (key, item) pair without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0]

    def is_empty(self) -> bool:
        """Return True when the queue holds no items."""
        return not self._heap

    def size(self) -> int:
        """Return the number of stored items."""
        return len(self._heap)

    def __len__(self) -> int:
        return len(self._heap)

    # ----- heap helpers ------------------------------------------------------
    def _greater(self, i: int, j: int) -> bool:
        return self._heap[i][0] > self._heap[j][0]

    def _swap(self, i: int, j: int) -> None:
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]

    def _swim(self, k: int) -> None:
        while k > 0:
            parent = (k - 1) // 2
            if not self._greater(parent, k):
                break
            self._swap(parent, k)
            k = parent

    def _sink(self, k: int) -> None:
        n = len(self._heap)
        while True:
            left = 2 * k + 1
            if left >= n:
                break
            child = left
            right = left + 1
            if right < n and self._greater(left, right):
                child = right
            if not self._greater(k, child):
                break
            self._swap(k, child)
            k = child


class ShortestPath:
    """Single-source optimal paths over a subway ``Graph``.

    Attributes:
        dist_to: Mapping station number -> total distance (meters) of the chosen
            optimal path from the source.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not isinstance(graph, Graph):
            raise TypeError("graph must be a Graph instance")
        if not graph.has_vertex(source):
            raise ValueError(f"source vertex {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to: dict[int, int] = {}
        self._transfers: dict[int, int] = {}
        self._best_state: dict[int, State] = {}
        self._edge_to: dict[State, tuple[State, Edge]] = {}
        self._run()

    # ----- label handling ----------------------------------------------------
    def _label(self, distance: int, transfers: int, nonpref: int) -> tuple:
        """Return the comparable cost label of a partial path.

        Every component is non-decreasing along a path, which keeps Dijkstra correct.
        """
        mode = self.config.mode
        if mode == "shortest_distance":
            return (distance, nonpref)
        if mode == "least_transfer":
            return (transfers, nonpref, distance)
        return (distance + transfers * TRANSFER_PENALTY_M + nonpref * PREFERENCE_PENALTY_M,)

    # ----- Dijkstra ----------------------------------------------------------
    def _run(self) -> None:
        cfg = self.config
        prefs = set(cfg.preferred_lines)

        start: State = (self.source, None)
        totals: dict[State, tuple[int, int, int]] = {start: (0, 0, 0)}
        labels: dict[State, tuple] = {start: self._label(0, 0, 0)}

        pq = MinPQ()
        pq.insert(labels[start], start)
        finalized: set[State] = set()

        while not pq.is_empty():
            label, state = pq.del_min()
            if state in finalized or label != labels[state]:
                continue  # stale queue entry
            finalized.add(state)

            vertex, last_line = state
            dist, transfers, nonpref = totals[state]

            for edge in self.graph.adj(vertex):
                nxt = edge.dest if edge.source == vertex else edge.source
                nxt_state: State = (nxt, edge.line)
                if nxt_state in finalized:
                    continue

                new_transfers = transfers
                if last_line is not None and last_line != edge.line:
                    new_transfers += 1
                if cfg.max_transfers is not None and new_transfers > cfg.max_transfers:
                    continue

                new_dist = dist + edge.distance
                new_nonpref = nonpref + (1 if prefs and edge.line not in prefs else 0)
                new_label = self._label(new_dist, new_transfers, new_nonpref)

                old = labels.get(nxt_state)
                if old is None or new_label < old:
                    labels[nxt_state] = new_label
                    totals[nxt_state] = (new_dist, new_transfers, new_nonpref)
                    self._edge_to[nxt_state] = (state, edge)
                    pq.insert(new_label, nxt_state)

        # Select the best state for every station.
        for state, label in labels.items():
            vertex = state[0]
            current = self._best_state.get(vertex)
            if current is None or label < labels[current]:
                self._best_state[vertex] = state

        for vertex, state in self._best_state.items():
            self.dist_to[vertex] = totals[state][0]
            self._transfers[vertex] = totals[state][1]

    # ----- public query API --------------------------------------------------
    def has_path_to(self, target: int) -> bool:
        """Return True if ``target`` is reachable under the configured constraints."""
        return target in self._best_state

    def distance_to(self, target: int) -> int:
        """Return the total distance (meters) of the optimal path to ``target``.

        Raises:
            ValueError: If the target is unreachable.
        """
        if not self.has_path_to(target):
            raise ValueError(f"no path to vertex {target}")
        return self.dist_to[target]

    def path_with_edges(self, target: int) -> tuple[list[int], list[Edge]]:
        """Backtrack the optimal path to ``target``.

        Returns:
            A tuple (stations, edges) where ``stations`` lists station numbers from
            the source to the target and ``edges`` lists the traversed edges in
            order. If unreachable, returns ([], []).
        """
        if not self.has_path_to(target):
            return [], []
        state = self._best_state[target]
        vertices = [target]
        edges: list[Edge] = []
        while state in self._edge_to:
            prev_state, edge = self._edge_to[state]
            edges.append(edge)
            vertices.append(prev_state[0])
            state = prev_state
        vertices.reverse()
        edges.reverse()
        return vertices, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the optimal path to ``target``.

        Raises:
            ValueError: If the target is unreachable.
        """
        if not self.has_path_to(target):
            raise ValueError(f"no path to vertex {target}")
        return self._transfers[target]
