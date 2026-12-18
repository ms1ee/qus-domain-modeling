"""Shortest path computation on the subway graph using Dijkstra's algorithm.

Search is performed over states (station, arrival line, transfers so far), which
allows transfer penalties and transfer limits to be applied correctly at
multi-line interchange stations.

Modes:
    shortest_distance : minimise total distance in meters (default).
    least_transfer    : minimise transfers first, distance second.
    comprehensive     : minimise distance plus a transfer penalty expressed in meters
                        (5 minutes at 1.5 minutes per km is about 3333 m).

Ties between routes of equal optimisation cost are resolved in favour of fewer
stations passed, using a negligible per-edge cost.

``ShortestPath.dist_to`` always reports the real travelled distance in meters of
the chosen path; the penalties only influence which path is chosen.

Line preference is a soft constraint: edges on lines other than the preferred
line(s) receive an extra penalty during the search.
"""

import heapq
import itertools
import math

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

LEAST_TRANSFER_PENALTY = 1e7               # dominates distance so transfers are minimised first
COMPREHENSIVE_TRANSFER_PENALTY_M = 5.0 / 1.5 * 1000.0   # 5 min expressed in meters
PREFERENCE_PENALTY_M = 1000.0              # penalty for edges off the preferred line(s)
HOP_TIEBREAK_COST = 1e-6                   # tiny per-station cost: ties prefer fewer stations
DEFAULT_TRANSFER_SEARCH_LIMIT = 10         # search cap when no max_transfers is configured


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of VALID_MODES (default shortest_distance).
        max_transfers: maximum allowed transfers, or None for no explicit limit.
        preferred_lines: list of preferred line names.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []


class MinPQ:
    """Binary-heap based minimum priority queue (ties broken by insertion order)."""

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, priority, item):
        """Insert an item with the given priority."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self):
        """Remove and return (priority, item) with the smallest priority."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        priority, _, item = heapq.heappop(self._heap)
        return priority, item

    def min_priority(self):
        """Return the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue has no items."""
        return not self._heap

    def __len__(self):
        return len(self._heap)


class ShortestPath:
    """Dijkstra-based path search from a source station.

    Attributes:
        dist_to: mapping station number -> real distance in meters of the chosen path.
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._state_cost = {}
        self._state_meters = {}
        self._parent = {}
        self._best_state = {}
        self._search()

    def _edge_cost(self, edge, is_transfer):
        """Compute the optimisation cost of traversing an edge."""
        cost = edge.distance
        mode = self.config.mode
        if is_transfer:
            if mode == MODE_LEAST_TRANSFER:
                cost += LEAST_TRANSFER_PENALTY
            elif mode == MODE_COMPREHENSIVE:
                cost += COMPREHENSIVE_TRANSFER_PENALTY_M
        if self.config.preferred_lines and edge.line not in self.config.preferred_lines:
            cost += PREFERENCE_PENALTY_M
        return cost + HOP_TIEBREAK_COST

    def _search(self):
        """Run Dijkstra's algorithm over (station, line, transfers) states."""
        limit = self.config.max_transfers
        if limit is None:
            limit = DEFAULT_TRANSFER_SEARCH_LIMIT

        start = (self.source, None, 0)
        self._state_cost[start] = 0.0
        self._state_meters[start] = 0.0
        pq = MinPQ()
        pq.insert(0.0, start)

        while not pq.is_empty():
            cost, state = pq.del_min()
            if cost > self._state_cost.get(state, math.inf):
                continue  # stale queue entry

            station, line, transfers = state
            if station not in self.dist_to:
                # First time a station is settled is its optimal search cost.
                self.dist_to[station] = self._state_meters[state]
                self._best_state[station] = state

            for edge in self.graph.adjacent(station):
                is_transfer = line is not None and edge.line != line
                new_transfers = transfers + (1 if is_transfer else 0)
                if new_transfers > limit:
                    continue
                new_cost = cost + self._edge_cost(edge, is_transfer)
                next_state = (edge.dest, edge.line, new_transfers)
                if new_cost < self._state_cost.get(next_state, math.inf):
                    self._state_cost[next_state] = new_cost
                    self._state_meters[next_state] = self._state_meters[state] + edge.distance
                    self._parent[next_state] = (state, edge)
                    pq.insert(new_cost, next_state)

    def is_reachable(self, target):
        """Return True if the target station can be reached from the source."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Reconstruct the path by backtracking from the target to the source.

        Returns:
            (list[station number], list[Edge]) in backtracking order: the first
            station is the target and the last is the source. The edge at index i
            connects nodes[i + 1] (earlier in travel) to nodes[i] (later in travel).
            Both lists are empty when the target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        nodes = []
        edges = []
        while True:
            nodes.append(state[0])
            if state not in self._parent:
                break
            previous, edge = self._parent[state]
            edges.append(edge)
            state = previous
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to the target."""
        _, edges = self.path_with_edges(target)
        return sum(1 for first, second in zip(edges, edges[1:]) if first.line != second.line)

    def distance_meters(self, target):
        """Return the total physical distance in meters of the path, or None if unreachable."""
        if target not in self._best_state:
            return None
        return self._state_meters[self._best_state[target]]
