"""Shortest path computation on the subway graph.

Dijkstra's algorithm is run over states ``(station_number, arrival_line)``
so that line changes (transfers) can be counted and optimized. A binary-heap
priority queue (``MinPQ``) keeps the complexity at O((V+E) log V) per state
space. Three optimization modes are supported:

* ``shortest_distance``  - minimize physical distance (meters).
* ``least_transfer``     - minimize transfers first, distance second.
* ``comprehensive``      - distance plus a penalty per transfer.

Line preference is a soft constraint: every edge that belongs to a line not
listed in ``preferred_lines`` incurs a fixed penalty in the optimization key
(the reported physical distance is never altered by the penalty).
"""

import heapq
import itertools
import math

TRANSFER_PENALTY_M = 1000.0          # equivalent extra meters per transfer (comprehensive mode)
LINE_PREFERENCE_PENALTY_M = 500.0    # equivalent extra meters per non-preferred edge
MODES = ("shortest_distance", "least_transfer", "comprehensive")


class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: One of ``MODES``.
        max_transfers: Maximum number of allowed transfers, or None for unlimited.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        if preferred_lines is None:
            self.preferred_lines = []
        elif isinstance(preferred_lines, str):
            self.preferred_lines = [preferred_lines]
        else:
            self.preferred_lines = list(preferred_lines)

    def validate(self):
        """Validate the configuration.

        Raises:
            ValueError: If the mode, transfer limit or preferred lines are invalid.
        """
        if self.mode not in MODES:
            raise ValueError(f"Unknown query mode '{self.mode}', expected one of {', '.join(MODES)}")
        if self.max_transfers is not None:
            if isinstance(self.max_transfers, bool) or not isinstance(self.max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if self.max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        if not all(isinstance(line, str) for line in self.preferred_lines):
            raise ValueError("preferred_lines must contain only strings")


class MinPQ:
    """Min priority queue implemented on top of a binary heap.

    Items are inserted with a comparable key. A monotonically increasing
    counter breaks ties so that items themselves never need to be compared.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert an item with the given key."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return ``(key, item)`` with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self):
        """Return the smallest key without removing it."""
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    def size(self):
        """Return the number of items in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)


class ShortestPath:
    """Single-source optimal path search over a ``Graph``.

    Attributes:
        dist_to: dict mapping station number -> physical distance (meters) of
            the optimal path found from the source.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Source vertex {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.config.validate()
        self.dist_to = {}
        self._transfers = {}      # station number -> transfer count of optimal path
        self._best_state = {}     # station number -> best state reaching it
        self._state_key = {}      # state -> optimization key
        self._state_cost = {}     # state -> (distance, transfers, penalty)
        self._parent = {}         # state -> (previous state, Edge)
        self._run()

    def _make_key(self, distance, transfers, penalty):
        """Build the lexicographic optimization key for the current mode.

        Each component is non-decreasing when extending a path, which keeps
        Dijkstra's algorithm correct.
        """
        mode = self.config.mode
        if mode == "shortest_distance":
            return (distance + penalty,)
        if mode == "least_transfer":
            return (transfers, penalty, distance)
        return (distance + penalty + TRANSFER_PENALTY_M * transfers, distance)

    def _run(self):
        preferred = set(self.config.preferred_lines)
        limit = self.config.max_transfers

        start = (self.source, None)
        self._state_cost[start] = (0.0, 0, 0.0)
        self._state_key[start] = self._make_key(0.0, 0, 0.0)

        pq = MinPQ()
        pq.insert(self._state_key[start], start)

        while not pq.is_empty():
            key, state = pq.del_min()
            if key != self._state_key[state]:
                continue  # stale entry
            node, arrival_line = state
            distance, transfers, penalty = self._state_cost[state]

            for edge in self.graph.adj(node):
                nxt = edge.other_end(node)
                changed = arrival_line is not None and edge.line != arrival_line
                new_transfers = transfers + (1 if changed else 0)
                if limit is not None and new_transfers > limit:
                    continue
                new_distance = distance + edge.distance
                new_penalty = penalty
                if preferred and edge.line not in preferred:
                    new_penalty += LINE_PREFERENCE_PENALTY_M

                next_state = (nxt, edge.line)
                new_key = self._make_key(new_distance, new_transfers, new_penalty)
                old_key = self._state_key.get(next_state)
                if old_key is None or new_key < old_key:
                    self._state_key[next_state] = new_key
                    self._state_cost[next_state] = (new_distance, new_transfers, new_penalty)
                    self._parent[next_state] = (state, edge)
                    pq.insert(new_key, next_state)

        # Pick the best state for every reachable station.
        for state, key in self._state_key.items():
            node = state[0]
            current = self._best_state.get(node)
            if current is None or key < self._state_key[current]:
                self._best_state[node] = state

        for node, state in self._best_state.items():
            distance, transfers, _ = self._state_cost[state]
            self.dist_to[node] = distance
            self._transfers[node] = transfers

    def has_path(self, target):
        """Return True if ``target`` is reachable under the current configuration."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the optimal path to ``target``.

        Returns:
            A tuple ``(stations, edges)`` where ``stations`` is the list of
            station numbers from source to target and ``edges`` the list of
            Edge objects traversed (``len(edges) == len(stations) - 1``).
            Returns ``([], [])`` if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        stations = []
        edges = []
        while True:
            stations.append(state[0])
            if state not in self._parent:
                break
            previous, edge = self._parent[state]
            edges.append(edge)
            state = previous
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the optimal path to ``target``.

        Returns:
            The transfer count, or -1 if the target is unreachable.
        """
        if target not in self._transfers:
            return -1
        return self._transfers[target]

    def distance_to(self, target):
        """Return the physical distance to ``target`` or ``math.inf`` if unreachable."""
        return self.dist_to.get(target, math.inf)
