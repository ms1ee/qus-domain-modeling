"""Shortest path computation.

Implements Dijkstra's algorithm on a state graph whose states are
``(station, arriving_line, transfer_count)``. Tracking the arriving line lets
the algorithm detect line changes (transfers) at interchange stations, and
tracking the transfer count makes the ``max_transfers`` limit exact.

Three query modes are supported:

* ``shortest_distance``  - minimise total physical distance.
* ``least_transfer``     - minimise transfers, then distance.
* ``comprehensive``      - minimise distance plus a penalty per transfer.

Line preferences are soft: edges on lines outside the preferred set receive
an extra penalty that is used only for path selection, not for reported
distances.
"""

import heapq
import itertools

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Upper bound on transfers explored when no explicit limit is configured.
DEFAULT_TRANSFER_CAP = 6
# Equivalent distance penalty per transfer used by the comprehensive mode (meters).
TRANSFER_PENALTY_M = 1500.0
# Extra selection cost per edge that is not on a preferred line (meters).
LINE_PREFERENCE_PENALTY_M = 800.0


class MinPQ:
    """Min-priority queue implemented on top of a binary heap (heapq).

    Items with equal keys are dequeued in insertion order.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert ``item`` with priority ``key``."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return ``(key, item)`` with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self) -> bool:
        """Return True if the queue has no items."""
        return not self._heap

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum number of transfers allowed, or None for the
            default cap (``DEFAULT_TRANSFER_CAP``).
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []


class ShortestPath:
    """Single-source shortest path computation.

    Attributes:
        source: Source station number.
        config: The ``PathfindingConfig`` used.
        dist_to: Mapping station number -> physical distance (meters) of the
            best path found to that station.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_node(source):
            raise ValueError(f"source {source!r} is not a vertex of the graph")
        self._graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._best_state = {}   # station -> best state (vertex, line, transfers)
        self._labels = {}       # state -> (effective_cost_distance, physical_distance, transfers)
        self._prev = {}         # state -> (previous_state, edge)
        self._transfer_limit = (
            self.config.max_transfers
            if self.config.max_transfers is not None
            else DEFAULT_TRANSFER_CAP
        )
        self._run()

    # ----- ordering key ------------------------------------------------------
    def _key(self, effective_distance, transfers):
        """Return the comparable priority key for a state under the current mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, effective_distance)
        if mode == MODE_COMPREHENSIVE:
            return (effective_distance + TRANSFER_PENALTY_M * transfers, transfers)
        return (effective_distance, transfers)

    # ----- Dijkstra ----------------------------------------------------------
    def _run(self):
        preferred = set(self.config.preferred_lines)
        limit = self._transfer_limit

        start = (self.source, None, 0)
        self._labels[start] = (0.0, 0.0, 0)
        best_key = {start: self._key(0.0, 0)}
        pq = MinPQ()
        pq.insert(best_key[start], start)
        done = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in done:
                continue
            done.add(state)

            vertex, line, transfers = state
            effective, physical, _ = self._labels[state]

            # The first state popped for a vertex has the minimal key among all
            # of its states, so it is the best way to reach that station.
            if vertex not in self._best_state:
                self._best_state[vertex] = state
                self.dist_to[vertex] = physical

            for edge in self._graph.adj(vertex):
                nxt = edge.other(vertex)
                # A transfer happens when the arriving line differs from the departing line.
                new_transfers = transfers + (1 if line is not None and edge.line != line else 0)
                if new_transfers > limit:
                    continue
                penalty = LINE_PREFERENCE_PENALTY_M if (preferred and edge.line not in preferred) else 0.0
                new_effective = effective + edge.distance + penalty
                new_physical = physical + edge.distance
                next_state = (nxt, edge.line, new_transfers)
                if next_state in done:
                    continue
                new_key = self._key(new_effective, new_transfers)
                old_key = best_key.get(next_state)
                if old_key is None or new_key < old_key:
                    best_key[next_state] = new_key
                    self._labels[next_state] = (new_effective, new_physical, new_transfers)
                    self._prev[next_state] = (state, edge)
                    pq.insert(new_key, next_state)

    # ----- queries -----------------------------------------------------------
    def has_path_to(self, target) -> bool:
        """Return True if ``target`` is reachable under the configured constraints."""
        return target in self._best_state

    def distance_to(self, target) -> float:
        """Return the physical distance (meters) of the path to ``target``.

        Raises:
            ValueError: If the target is unreachable.
        """
        if target not in self._best_state:
            raise ValueError(f"no path to {target!r}")
        return self.dist_to[target]

    def path_with_edges(self, target):
        """Return the station numbers and edges of the path from source to target.

        Returns:
            (list of station numbers from source to target, list of Edge objects).
            Both lists are empty if the target is unreachable. For source == target
            the station list is ``[source]`` and the edge list is empty.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        vertices = [state[0]]
        edges = []
        while state in self._prev:
            prev_state, edge = self._prev[state]
            edges.append(edge)
            vertices.append(prev_state[0])
            state = prev_state
        vertices.reverse()
        edges.reverse()
        return vertices, edges

    def get_transfer_count(self, target) -> int:
        """Return the number of line changes on the path to ``target``.

        Raises:
            ValueError: If the target is unreachable.
        """
        if target not in self._best_state:
            raise ValueError(f"no path to {target!r}")
        return self._labels[self._best_state[target]][2]
