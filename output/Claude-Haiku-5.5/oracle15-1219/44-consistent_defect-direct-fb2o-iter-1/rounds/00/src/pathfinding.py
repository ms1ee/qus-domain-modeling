"""Shortest-path computation for the subway network.

The search runs Dijkstra's algorithm over *states* of the form
``(station_number, line_of_arrival, transfers_so_far)``. Tracking the line
of arrival lets the algorithm count transfers exactly, which is needed for
the minimum-transfer, comprehensive and maximum-transfer features.
"""

import heapq
import itertools

from models import Graph, Edge


class MinPQ:
    """Min priority queue implemented on top of a binary heap.

    Items with equal keys are returned in insertion order.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, value):
        """Insert ``value`` with priority ``key``."""
        heapq.heappush(self._heap, (key, next(self._counter), value))

    def del_min(self):
        """Remove and return the ``(key, value)`` pair with the smallest key."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, value = heapq.heappop(self._heap)
        return key, value

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: List of line names that are preferred.
    """

    MODE_SHORTEST_DISTANCE = "shortest_distance"
    MODE_LEAST_TRANSFER = "least_transfer"
    MODE_COMPREHENSIVE = "comprehensive"
    VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

    # Transfer cap applied when the user does not set max_transfers. It keeps
    # the search finite; Beijing Subway trips rarely need this many transfers.
    DEFAULT_TRANSFER_CAP = 8
    # 5 minutes of transfer time, expressed as meters at 1.5 min per km.
    TRANSFER_PENALTY_M = 3333
    # Lexicographic weight: one transfer outweighs any realistic distance.
    LEAST_TRANSFER_WEIGHT = 10 ** 9
    # Extra cost (in meters) for riding a line that is not preferred.
    PREFERENCE_PENALTY_M = 1000

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in self.VALID_MODES:
            raise ValueError(
                f"Unknown mode '{mode}', expected one of {', '.join(self.VALID_MODES)}"
            )
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        if preferred_lines is None:
            preferred_lines = []
        elif isinstance(preferred_lines, str):
            preferred_lines = [preferred_lines]
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines)


class ShortestPath:
    """Single-source optimal paths computed with Dijkstra's algorithm.

    Attributes:
        dist_to: dict mapping station number -> actual distance (meters) of the
            chosen path from the source.
    """

    def __init__(self, graph, source, config=None):
        if not isinstance(graph, Graph):
            raise TypeError("graph must be a Graph instance")
        if not graph.has_node(source):
            raise ValueError(f"Source station number {source} is not in the graph")
        self._graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()

        self.dist_to = {}
        self._cost_to = {}
        self._transfers = {}
        self._best_state = {}
        self._parent = {}
        self._run()

    # ------------------------------------------------------------------
    # Cost model
    # ------------------------------------------------------------------
    def _transfer_cap(self):
        if self.config.max_transfers is not None:
            return self.config.max_transfers
        return PathfindingConfig.DEFAULT_TRANSFER_CAP

    def _step_cost(self, edge, is_transfer):
        """Cost of traversing ``edge`` according to the configured mode."""
        cost = edge.distance
        mode = self.config.mode
        if is_transfer:
            if mode == PathfindingConfig.MODE_LEAST_TRANSFER:
                cost += PathfindingConfig.LEAST_TRANSFER_WEIGHT
            elif mode == PathfindingConfig.MODE_COMPREHENSIVE:
                cost += PathfindingConfig.TRANSFER_PENALTY_M
        if self.config.preferred_lines and edge.line not in self.config.preferred_lines:
            cost += PathfindingConfig.PREFERENCE_PENALTY_M
        return cost

    # ------------------------------------------------------------------
    # Dijkstra over (station, line, transfers) states
    # ------------------------------------------------------------------
    def _run(self):
        cap = self._transfer_cap()
        start = (self.source, None, 0)

        best = {start: 0}
        distance = {start: 0}
        parent = {start: None}
        settled = set()

        pq = MinPQ()
        pq.insert(0, start)

        while not pq.is_empty():
            cost, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            node, line, transfers = state

            for edge in self._graph.adj(node):
                is_transfer = line is not None and edge.line != line
                new_transfers = transfers + (1 if is_transfer else 0)
                if new_transfers > cap:
                    continue
                new_state = (edge.dest, edge.line, new_transfers)
                if new_state in settled:
                    continue
                new_cost = cost + self._step_cost(edge, is_transfer)
                if new_state not in best or new_cost < best[new_state]:
                    best[new_state] = new_cost
                    distance[new_state] = distance[state] + edge.distance
                    parent[new_state] = (state, edge)
                    pq.insert(new_cost, new_state)

        self._parent = parent
        # Pick, for every station, the best state reaching it
        # (lowest cost, then fewest transfers).
        for state, cost in best.items():
            node = state[0]
            current = self._cost_to.get(node)
            if (
                current is None
                or cost < current
                or (cost == current and state[2] < self._transfers[node])
            ):
                self._cost_to[node] = cost
                self._transfers[node] = state[2]
                self._best_state[node] = state
                self.dist_to[node] = distance[state]

    # ------------------------------------------------------------------
    # Public queries
    # ------------------------------------------------------------------
    def has_path_to(self, target):
        """Return True if ``target`` is reachable from the source."""
        return target in self._best_state

    def cost_to(self, target):
        """Return the optimisation cost of the best path (mode-dependent)."""
        if target not in self._cost_to:
            raise ValueError(f"Station {target} is not reachable from the source")
        return self._cost_to[target]

    def path_with_edges(self, target):
        """Reconstruct the path from the source to ``target``.

        Returns:
            tuple: ``(station_numbers, edges)`` in travel order, where
            ``station_numbers`` starts with the source and ends with ``target``
            and ``edges`` has one fewer element. ``([], [])`` if unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        nodes = []
        edges = []
        while True:
            nodes.append(state[0])
            link = self._parent[state]
            if link is None:
                break
            prev_state, edge = link
            edges.append(edge)
            state = prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Number of line changes on the best path to ``target`` (0 if unreachable)."""
        return self._transfers.get(target, 0)
