"""Shortest path search (Dijkstra) over the subway graph.

Search runs over states (station number, line of arrival). This lets the
algorithm count transfers exactly: a transfer happens whenever the next
edge uses a different line from the one that brought the traveller to the
current station.
"""

import heapq
import itertools
import math

from .models import Edge

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance (meters) added per transfer in comprehensive mode.
TRANSFER_PENALTY_M = 800.0
# Equivalent distance (meters) added per edge that is not on a preferred line.
PREFERENCE_PENALTY_M = 500.0


class PathfindingConfig:
    """Options controlling a path query.

    Attributes:
        mode: one of VALID_MODES (default: shortest_distance).
        max_transfers: maximum number of transfers allowed, or None for no limit.
        preferred_lines: list of line names that are preferred.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unsupported mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class MinPQ:
    """Binary min-priority queue (heap based) used by Dijkstra's algorithm.

    Insert and delete-min run in O(log n); an insertion counter breaks ties
    so that items themselves never need to be comparable.
    """

    def __init__(self):
        self._heap = []
        self._seq = itertools.count()

    @property
    def size(self):
        return len(self._heap)

    @property
    def heap(self):
        """The keys currently stored in the heap."""
        return [entry[0] for entry in self._heap]

    def is_empty(self):
        return not self._heap

    def insert(self, key, item):
        heapq.heappush(self._heap, (key, next(self._seq), item))

    def min_key(self):
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def del_min(self):
        """Remove and return the (key, item) pair with the smallest key."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, item = heapq.heappop(self._heap)
        return key, item


class ShortestPath:
    """Dijkstra-based path computation from a single source station.

    Attributes:
        dist_to: dict station number -> actual distance in meters of the best path.
            Every vertex of the graph is present; unreachable vertices map to infinity.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"unknown source station number: {source}")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self._preferred = set(self.config.preferred_lines)
        self._cost = {}      # state -> cost tuple (lower is better)
        self._totals = {}    # state -> (distance, transfers, off_preference_edges)
        self._edge_to = {}   # state -> (previous state, Edge)
        self._best_state = {}
        self.dist_to = {}
        self._run()

    def _cost_of(self, distance, transfers, off_preference):
        """Cost tuple for a partial path, according to the configured mode.

        Every component is non-decreasing along a path, so Dijkstra's
        algorithm remains correct with these tuple costs.
        """
        penalty = PREFERENCE_PENALTY_M * off_preference
        mode = self.config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            return (distance + penalty, transfers)
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, distance + penalty)
        # MODE_COMPREHENSIVE: weighted combination of distance and transfers.
        return (distance + penalty + TRANSFER_PENALTY_M * transfers, transfers)

    def _run(self):
        max_transfers = self.config.max_transfers
        start = (self.source, None)
        self._totals[start] = (0.0, 0, 0)
        self._cost[start] = self._cost_of(0.0, 0, 0)

        pq = MinPQ()
        pq.insert(self._cost[start], start)
        while not pq.is_empty():
            cost, state = pq.del_min()
            if cost != self._cost[state]:
                continue  # stale queue entry
            node, line = state
            dist, transfers, off_pref = self._totals[state]
            for edge in self.graph.neighbors(node):
                nxt = edge.other(node)
                new_transfers = transfers + (1 if line is not None and line != edge.line else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                new_off = off_pref + (1 if self._preferred and edge.line not in self._preferred else 0)
                new_dist = dist + edge.weight
                new_state = (nxt, edge.line)
                new_cost = self._cost_of(new_dist, new_transfers, new_off)
                old = self._cost.get(new_state)
                if old is None or new_cost < old:
                    self._cost[new_state] = new_cost
                    self._totals[new_state] = (new_dist, new_transfers, new_off)
                    self._edge_to[new_state] = (state, edge)
                    pq.insert(new_cost, new_state)

        # Pick the best arrival state for every reachable station. The source
        # state is inserted first, so it wins ties.
        for state, cost in self._cost.items():
            node = state[0]
            current = self._best_state.get(node)
            if current is None or cost < self._cost[current]:
                self._best_state[node] = state

        self.dist_to = {vertex: math.inf for vertex in self.graph.vertices()}
        for node, st in self._best_state.items():
            self.dist_to[node] = self._totals[st][0]

    def has_path(self, target):
        """Return True if `target` is reachable under the current configuration."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Reconstruct the path from the source to `target`.

        Returns:
            (list[int], list[Edge]): station numbers from source to target and the
            edges between consecutive stations. Each returned edge is oriented along
            the path, i.e. edge.source is the station before it and edge.dest the
            station after it. Both lists are empty if unreachable.
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []
        nodes = []
        edges = []
        seen = set()
        current = state
        while True:
            nodes.append(current[0])
            if current not in self._edge_to or current in seen:
                break
            seen.add(current)
            previous, edge = self._edge_to[current]
            oriented = Edge(previous[0], current[0], edge.distance, edge.line)
            edges.append(oriented)
            current = previous
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Number of line changes on the best path to `target` (0 if unreachable)."""
        state = self._best_state.get(target)
        if state is None:
            return 0
        return self._totals[state][1]
