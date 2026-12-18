"""
Shortest path computation for the subway network.

Dijkstra's algorithm runs on states ``(station, arrival_line)`` so that line
changes (transfers) can be counted and penalised. The priority queue is a
binary heap (``MinPQ``), giving O((V+E) log V) behaviour for the per-state graph.

Modes:
    shortest_distance  -- minimise physical distance only
    least_transfer     -- minimise number of transfers first, then distance
    comprehensive      -- trade-off between distance and transfers
"""

import itertools
import heapq


SHORTEST_DISTANCE = "shortest_distance"
LEAST_TRANSFER = "least_transfer"
COMPREHENSIVE = "comprehensive"
MODES = (SHORTEST_DISTANCE, LEAST_TRANSFER, COMPREHENSIVE)

# Extra cost (in "meter equivalents") added for every line change.
TRANSFER_PENALTY_M = {
    SHORTEST_DISTANCE: 0.0,
    LEAST_TRANSFER: 1e7,       # dominates distance -> fewest transfers first
    COMPREHENSIVE: 1000.0,
}

# Soft penalty for riding a line not listed in the line preference.
PREFERRED_LINE_PENALTY_M = 500.0


class MinPQ:
    """Min priority queue implemented on a binary heap.

    Items with equal keys are dequeued in insertion order.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, value):
        """Insert ``value`` with priority ``key``."""
        heapq.heappush(self._heap, (key, next(self._counter), value))

    def del_min(self):
        """Remove and return ``(key, value)`` with the smallest key."""
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        key, _, value = heapq.heappop(self._heap)
        return key, value

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("min_key from an empty priority queue")
        return self._heap[0][0]

    def is_empty(self):
        return not self._heap

    @property
    def size(self):
        return len(self._heap)


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of MODES
        max_transfers: maximum allowed transfers, or None for no limit
        preferred_lines: list of line names that are preferred
    """

    def __init__(self, mode=SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in MODES:
            raise ValueError(f"Unknown path mode '{mode}'")
        if max_transfers is not None:
            if not isinstance(max_transfers, int) or isinstance(max_transfers, bool):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class ShortestPath:
    """Dijkstra-based shortest path search from a single source station.

    Args:
        graph: models.Graph instance
        source: station number of the starting station
        config: PathfindingConfig (defaults to shortest_distance mode)

    Attributes:
        dist_to: station number -> physical distance (meters) of the chosen path
    """

    def __init__(self, graph, source, config=None):
        if source not in graph.adj:
            raise ValueError(f"Source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self._best = {}          # state -> (cost, physical distance, transfers)
        self._prev = {}          # state -> (previous state, edge used)
        self._vertex_state = {}  # station number -> best state reaching it
        self._run()

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line) states."""
        graph = self.graph
        max_transfers = self.config.max_transfers
        penalty = TRANSFER_PENALTY_M[self.config.mode]
        preferred = set(self.config.preferred_lines)

        start = (self.source, None)
        self._best[start] = (0.0, 0.0, 0)
        pq = MinPQ()
        pq.insert(0.0, start)

        while not pq.is_empty():
            cost, state = pq.del_min()
            best_cost, dist, transfers = self._best[state]
            if cost > best_cost:
                continue  # stale queue entry
            vertex, line = state

            for edge in graph.neighbors(vertex):
                nxt = edge.other(vertex)
                step = edge.weight
                new_transfers = transfers

                if line is not None and edge.line != line:
                    if max_transfers is not None and transfers + 1 > max_transfers:
                        continue  # would exceed the transfer limit
                    new_transfers += 1
                    step += penalty

                if preferred and edge.line not in preferred:
                    step += PREFERRED_LINE_PENALTY_M

                new_cost = cost + step
                new_state = (nxt, edge.line)
                existing = self._best.get(new_state)
                if existing is None or new_cost < existing[0]:
                    self._best[new_state] = (new_cost, dist + edge.weight, new_transfers)
                    self._prev[new_state] = (state, edge)
                    pq.insert(new_cost, new_state)

        # Pick the cheapest state for every reachable station.
        for state, (cost, _, _) in self._best.items():
            vertex = state[0]
            current = self._vertex_state.get(vertex)
            if current is None or cost < self._best[current][0]:
                self._vertex_state[vertex] = state

        self.dist_to = {
            vertex: self._best[state][1]
            for vertex, state in self._vertex_state.items()
        }

    def has_path(self, target):
        """Return True if ``target`` is reachable under the current constraints."""
        return target in self._vertex_state

    def distance_to(self, target):
        """Physical distance in meters to ``target``, or None if unreachable."""
        return self.dist_to.get(target)

    def path_with_edges(self, target):
        """Return ``(stations, edges)`` of the best path to ``target``.

        ``stations`` is the ordered list of station numbers from source to
        target; ``edges`` is the ordered list of Edge objects between them.
        Both lists are empty when the target is unreachable.
        """
        if target not in self._vertex_state:
            return [], []
        state = self._vertex_state[target]
        vertices = []
        edges = []
        while True:
            vertices.append(state[0])
            if state not in self._prev:
                break  # reached the source state
            prev_state, edge = self._prev[state]
            edges.append(edge)
            state = prev_state
        vertices.reverse()
        edges.reverse()
        return vertices, edges

    def get_transfer_count(self, target):
        """Number of line changes along the path to ``target``."""
        _, edges = self.path_with_edges(target)
        count = 0
        for i in range(1, len(edges)):
            if edges[i].line != edges[i - 1].line:
                count += 1
        return count
