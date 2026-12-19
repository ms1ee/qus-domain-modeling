"""Shortest path computation over the subway network.

Dijkstra's algorithm is run over states (station, arrival line, transfers
so far). Each state's cost is a tuple:

    (non-preferred segments, weighted cost)

where the weighted cost is the physical distance in meters plus any
transfer penalty of the query mode. Comparing tuples means line preference
is applied first (a route that stays on preferred lines always wins), and
the mode's cost decides among routes with the same preference profile.
"""

import itertools
import math

MODES = ("shortest_distance", "least_transfer", "comprehensive")

# Composite-score penalty per transfer, expressed in meters-equivalent
# (about 5 minutes at 1.5 minutes per kilometer).
TRANSFER_PENALTY_M = 3333.0

# Penalty per transfer used when minimizing transfers (dominates distance).
LEAST_TRANSFER_PENALTY = 1e9

# Extra transfers allowed above the number of distinct lines when no limit is set.
DEFAULT_TRANSFER_HEADROOM = 2


class MinPQ:
    """Min-priority queue implemented as a binary heap.

    Items must be comparable; tuples of (priority, sequence, payload) are
    used by the shortest-path algorithm to keep ordering deterministic.
    """

    def __init__(self):
        self._pq = [None]  # 1-indexed binary heap storage
        self._n = 0

    @property
    def size(self):
        """Number of items currently in the queue."""
        return self._n

    def is_empty(self):
        """Return True if the queue has no items."""
        return self._n == 0

    def min(self):
        """Return the smallest item without removing it."""
        if self.is_empty():
            raise IndexError("MinPQ is empty")
        return self._pq[1]

    def insert(self, item):
        """Insert an item into the queue."""
        self._n += 1
        if len(self._pq) <= self._n:
            self._pq.append(item)
        else:
            self._pq[self._n] = item
        self._swim(self._n)

    def del_min(self):
        """Remove and return the smallest item."""
        if self.is_empty():
            raise IndexError("MinPQ is empty")
        top = self._pq[1]
        self._pq[1] = self._pq[self._n]
        self._pq[self._n] = None
        self._n -= 1
        self._sink(1)
        return top

    def _greater(self, i, j):
        return self._pq[i] > self._pq[j]

    def _exchange(self, i, j):
        self._pq[i], self._pq[j] = self._pq[j], self._pq[i]

    def _swim(self, k):
        while k > 1 and self._greater(k // 2, k):
            self._exchange(k // 2, k)
            k //= 2

    def _sink(self, k):
        while 2 * k <= self._n:
            j = 2 * k
            if j < self._n and self._greater(j, j + 1):
                j += 1
            if not self._greater(k, j):
                break
            self._exchange(k, j)
            k = j


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of MODES.
        max_transfers: Maximum number of transfers allowed, or None for no explicit limit.
        preferred_lines: List of preferred line names.
    """

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        if mode not in MODES:
            raise ValueError(f"Unknown query mode: {mode}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must not be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class ShortestPath:
    """Single-source shortest path computation on a subway Graph.

    Attributes:
        dist_to: dict mapping station number to the physical distance in meters
            of the best path from the source.
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._best_state = {}
        self._parent = {}

        if self.config.max_transfers is None:
            distinct_lines = {edge.line for edge in self.graph.edges()}
            self._cap = len(distinct_lines) + DEFAULT_TRANSFER_HEADROOM
        else:
            self._cap = self.config.max_transfers

        if self.config.mode == "shortest_distance":
            self._transfer_penalty = 0.0
        elif self.config.mode == "least_transfer":
            self._transfer_penalty = LEAST_TRANSFER_PENALTY
        else:
            self._transfer_penalty = TRANSFER_PENALTY_M

        self._preferred = set(self.config.preferred_lines)

        self._run()

    def _run(self):
        """Run Dijkstra's algorithm over (station, line, transfers) states."""
        start = (self.source, None, 0)
        cost_of = {start: (0, 0.0)}
        dist_of = {start: 0.0}
        pq = MinPQ()
        seq = itertools.count()
        pq.insert(((0, 0.0), next(seq), start))

        while not pq.is_empty():
            cost, _, state = pq.del_min()
            if cost > cost_of[state]:
                continue  # stale queue entry
            node, line, transfers = state
            for edge in self.graph.adjacent(node):
                new_transfers = transfers
                penalty = 0.0
                if line is not None and edge.line != line:
                    new_transfers += 1
                    if new_transfers > self._cap:
                        continue
                    penalty += self._transfer_penalty
                violation = 0
                if self._preferred and edge.line not in self._preferred:
                    violation = 1
                new_state = (edge.dest, edge.line, new_transfers)
                new_cost = (cost_of[state][0] + violation, cost_of[state][1] + edge.weight + penalty)
                if new_cost < cost_of.get(new_state, (math.inf, math.inf)):
                    cost_of[new_state] = new_cost
                    dist_of[new_state] = dist_of[state] + edge.weight
                    self._parent[new_state] = (state, edge)
                    pq.insert((new_cost, next(seq), new_state))

        best_cost = {}
        for state, cost in cost_of.items():
            node = state[0]
            if node not in best_cost or cost < best_cost[node]:
                best_cost[node] = cost
                self._best_state[node] = state
                self.dist_to[node] = dist_of[state]

    def has_path_to(self, target):
        """Return True if the target station is reachable within the constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the complete path from the source to the target.

        Args:
            target: Target station number.

        Returns:
            tuple: (list of station numbers from source to target, list of Edge
            objects along the path). Both are empty if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        stations = [target]
        edges = []
        while state in self._parent:
            prev_state, edge = self._parent[state]
            edges.append(edge)
            stations.append(prev_state[0])
            state = prev_state
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line transfers on the best path to the target.

        Returns 0 if the target is unreachable.
        """
        if target not in self._best_state:
            return 0
        return self._best_state[target][2]
