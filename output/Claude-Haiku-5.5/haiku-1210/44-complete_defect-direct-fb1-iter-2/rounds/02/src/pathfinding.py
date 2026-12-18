"""Shortest path computation for the subway network.

Implements Dijkstra's algorithm with a heap-based priority queue
(``MinPQ``), O((V+E) log V) for the distance-only search. The search runs
over states ``(station, current_line, transfers_so_far)`` so that transfer
limits, line preferences and transfer penalties can be honoured while
still returning per-station results.
"""

import heapq
import math

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")

# Extra cost (in meters-equivalent) added for each transfer in comprehensive mode.
COMPREHENSIVE_TRANSFER_PENALTY = 500.0
# Very large cost per transfer used to make least_transfer mode lexicographic.
LEAST_TRANSFER_WEIGHT = 1e9
# Soft penalty added to segments not on preferred lines (when preferences are set).
PREFERENCE_PENALTY = 300.0


class MinPQ:
    """Min priority queue backed by ``heapq``.

    Items with equal keys are served in insertion order.
    """

    def __init__(self):
        self._heap = []
        self._counter = 0

    def insert(self, key, item):
        """Insert an item with the given priority key."""
        heapq.heappush(self._heap, (key, self._counter, item))
        self._counter += 1

    def del_min(self):
        """Remove and return ``(key, item)`` with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("min_key from an empty priority queue")
        return self._heap[0][0]

    def is_empty(self):
        return not self._heap

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """Configuration for path queries.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: List of line names that are preferred.
    """

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class ShortestPath:
    """Dijkstra-based shortest path search from a single source station.

    Attributes:
        dist_to: dict mapping station number -> actual travelled distance (m)
            of the chosen path from the source.
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self.transfers_to = {}
        self._state_cost = {}
        self._state_dist = {}
        self._pred = {}
        self._state_of = {}
        # An unknown source has no reachable stations; leave all results empty.
        if graph.has_vertex(source):
            self._run()

    # ------------------------------------------------------------------ helpers
    def _transfer_cap(self):
        """Maximum number of transfers explored during the search."""
        if self.config.max_transfers is not None:
            return int(self.config.max_transfers)
        return max(2, 2 * len(self.graph.lines()))

    def _step_cost(self, edge, transfer):
        """Search cost of traversing ``edge`` according to the configured mode."""
        penalty = 0.0
        prefs = self.config.preferred_lines
        if prefs and edge.line not in prefs:
            penalty = PREFERENCE_PENALTY

        mode = self.config.mode
        if mode == "least_transfer":
            return (LEAST_TRANSFER_WEIGHT if transfer else 0.0) + edge.weight + penalty
        if mode == "comprehensive":
            return edge.weight + (COMPREHENSIVE_TRANSFER_PENALTY if transfer else 0.0) + penalty
        return edge.weight + penalty

    def _run(self):
        """Execute Dijkstra's algorithm over the (station, line, transfers) state space."""
        cap = self._transfer_cap()
        start = (self.source, None, 0)
        self._state_cost[start] = 0.0
        self._state_dist[start] = 0.0
        self._pred[start] = None

        pq = MinPQ()
        pq.insert(0.0, start)
        done = set()
        first_state_for_node = {}

        while not pq.is_empty():
            cost, state = pq.del_min()
            if state in done:
                continue
            done.add(state)
            node, line, transfers = state

            if node not in first_state_for_node:
                first_state_for_node[node] = state
                self.dist_to[node] = self._state_dist[state]
                self.transfers_to[node] = transfers

            for edge in self.graph.adjacent(node):
                transfer = line is not None and edge.line != line
                new_transfers = transfers + (1 if transfer else 0)
                if new_transfers > cap:
                    continue
                new_state = (edge.dest, edge.line, new_transfers)
                if new_state in done:
                    continue
                new_cost = cost + self._step_cost(edge, transfer)
                if new_cost < self._state_cost.get(new_state, math.inf):
                    self._state_cost[new_state] = new_cost
                    self._state_dist[new_state] = self._state_dist[state] + edge.weight
                    self._pred[new_state] = (state, edge)
                    pq.insert(new_cost, new_state)

        self._state_of = first_state_for_node

    # --------------------------------------------------------------- public API
    def has_path_to(self, target):
        """Return True if ``target`` is reachable from the source."""
        return target in self._state_of

    def path_with_edges(self, target):
        """Reconstruct the path from the source to ``target``.

        Returns:
            tuple: ``(stations, edges)`` where ``stations`` is the list of
            station numbers from source to target (inclusive) and ``edges``
            the list of traversed ``Edge`` objects. Both are empty if the
            target is unreachable.
        """
        if target not in self._state_of:
            return [], []
        state = self._state_of[target]
        stations = []
        edges = []
        while True:
            stations.append(state[0])
            pred = self._pred.get(state)
            if pred is None:
                break
            prev_state, edge = pred
            edges.append(edge)
            state = prev_state
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to ``target``."""
        _, edges = self.path_with_edges(target)
        count = 0
        for i in range(1, len(edges)):
            if edges[i].line != edges[i - 1].line:
                count += 1
        return count
