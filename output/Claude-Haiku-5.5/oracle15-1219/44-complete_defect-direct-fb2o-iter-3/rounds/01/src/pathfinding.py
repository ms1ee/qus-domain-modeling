"""Shortest-path computation for the subway network.

Implements Dijkstra's algorithm with a binary-heap priority queue (MinPQ).
The search runs over states (station, line of the arriving edge), which allows
transfer counting, maximum-transfer limits and line preferences.
Complexity: O((V + E) log V) for the standard distance-based search.
"""

import heapq
import itertools

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Cost added for each transfer in the comprehensive mode (expressed in meters).
TRANSFER_PENALTY_METERS = 1000.0
# Dominant cost per transfer in the least-transfer mode (lexicographic ordering).
LEAST_TRANSFER_WEIGHT = 1e9
# Cost added to edges that are not on a preferred line (expressed in meters).
NON_PREFERRED_LINE_PENALTY = 300.0


class PathNotFoundError(Exception):
    """Raised when no path exists under the given constraints."""


class MinPQ:
    """Min priority queue implemented on top of a binary heap.

    Items with equal priority are returned in insertion order thanks to a
    monotonically increasing tie-breaker, so items themselves never need to
    be comparable.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, priority, item):
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self):
        """Remove and return ``(priority, item)`` with the smallest priority."""
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        priority, _, item = heapq.heappop(self._heap)
        return priority, item

    def min_priority(self):
        if not self._heap:
            raise IndexError("min_priority from an empty priority queue")
        return self._heap[0][0]

    def is_empty(self):
        return not self._heap

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """Query configuration.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum allowed number of transfers, or None for no limit.
        preferred_lines: list of preferred line names (empty means no preference).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class ShortestPath:
    """Dijkstra-based shortest path search from a single source station.

    Attributes:
        dist_to: mapping station number -> total travelled distance (meters)
            of the best route found to that station.
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self._best_state = {}   # station -> best (station, line) state
        self._state_dist = {}   # state -> travelled distance
        self._state_trans = {}  # state -> transfer count
        self._edge_to = {}      # state -> (previous state, edge)
        self._search()

    def _edge_cost(self, edge, transfer):
        """Cost used by the priority queue for traversing ``edge``."""
        cfg = self.config
        cost = float(edge.weight)
        if transfer:
            if cfg.mode == MODE_LEAST_TRANSFER:
                cost += LEAST_TRANSFER_WEIGHT
            elif cfg.mode == MODE_COMPREHENSIVE:
                cost += TRANSFER_PENALTY_METERS
        if cfg.preferred_lines and edge.line not in cfg.preferred_lines:
            cost += NON_PREFERRED_LINE_PENALTY
        return cost

    def _search(self):
        """Run Dijkstra's algorithm over (station, line) states."""
        cfg = self.config
        start = (self.source, None)
        cost_to = {start: 0.0}
        self._state_dist[start] = 0
        self._state_trans[start] = 0

        pq = MinPQ()
        pq.insert(0.0, start)
        while not pq.is_empty():
            cost, state = pq.del_min()
            if cost > cost_to[state]:
                continue  # stale queue entry
            vertex, line = state

            # The first settled state of a station has the minimal cost among
            # all of its states, so it defines the best route to that station.
            if vertex not in self._best_state:
                self._best_state[vertex] = state
                self.dist_to[vertex] = self._state_dist[state]

            for edge in self.graph.adj(vertex):
                transfer = line is not None and edge.line != line
                transfers = self._state_trans[state] + (1 if transfer else 0)
                if cfg.max_transfers is not None and transfers > cfg.max_transfers:
                    continue
                new_state = (edge.dest, edge.line)
                new_cost = cost + self._edge_cost(edge, transfer)
                if new_state not in cost_to or new_cost < cost_to[new_state]:
                    cost_to[new_state] = new_cost
                    self._state_dist[new_state] = self._state_dist[state] + edge.weight
                    self._state_trans[new_state] = transfers
                    self._edge_to[new_state] = (state, edge)
                    pq.insert(new_cost, new_state)

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the configured constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return ``(stations, edges)`` from the source to ``target``.

        ``stations`` is a list of station numbers starting with the source and
        ending with the target; ``edges`` is the list of traversed edges.

        Raises:
            PathNotFoundError: if the target cannot be reached.
        """
        if target not in self._best_state:
            raise PathNotFoundError(f"No path found to station {target}")
        state = self._best_state[target]
        stations = [target]
        edges = []
        while state in self._edge_to:
            previous, edge = self._edge_to[state]
            edges.append(edge)
            stations.append(previous[0])
            state = previous
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line transfers on the best route to ``target``."""
        if target not in self._best_state:
            raise PathNotFoundError(f"No path found to station {target}")
        return self._state_trans[self._best_state[target]]
