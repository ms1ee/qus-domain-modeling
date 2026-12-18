"""Path calculation for the subway network.

Implements a binary-heap priority queue (``MinPQ``) and Dijkstra's shortest
path algorithm (``ShortestPath``). Dijkstra runs over states of the form
``(station_number, line_of_last_edge)`` so that line changes (transfers) can be
counted and penalised exactly. Complexity is O((V+E) log V) for the usual
number of line states per station.

Modes:
    shortest_distance: minimise total physical distance.
    least_transfer:    minimise transfers first (large penalty), then distance.
    comprehensive:     distance plus a moderate penalty per transfer.

Line preference adds a penalty to segments that are not on a preferred line.
``max_transfers`` prunes any route that would exceed the transfer limit.
"""

import heapq
import itertools
import math

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Penalties are expressed in meters-equivalent cost units.
PREFERENCE_PENALTY_M = 2000.0
COMPREHENSIVE_TRANSFER_PENALTY_M = 1500.0
LEAST_TRANSFER_PENALTY_M = 1_000_000.0


class PathNotFoundError(Exception):
    """Raised when no path satisfies the query constraints."""


class MinPQ:
    """Min priority queue backed by a binary heap (heapq).

    Items with equal keys are dequeued in insertion order; items themselves
    are never compared.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert ``item`` with priority ``key``."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return ``(key, item)`` with the smallest key."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    def size(self):
        """Return the number of queued items."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """Query configuration for path calculation.

    Attributes:
        mode: One of ``MODES``.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: List of line names to prefer.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in MODES:
            raise ValueError(f"Unknown mode {mode!r}; expected one of {MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        if preferred_lines is None:
            self.preferred_lines = []
        else:
            self.preferred_lines = list(preferred_lines)

    def transfer_penalty(self):
        """Return the cost added for every transfer according to the mode."""
        if self.mode == MODE_LEAST_TRANSFER:
            return LEAST_TRANSFER_PENALTY_M
        if self.mode == MODE_COMPREHENSIVE:
            return COMPREHENSIVE_TRANSFER_PENALTY_M
        return 0.0


class ShortestPath:
    """Dijkstra shortest path from one source station to every reachable station.

    Attributes:
        dist_to: Mapping of station number to the physical distance (meters)
            of the best path found from the source.
    """

    def __init__(self, graph, source, config=None):
        """Run the search.

        Args:
            graph: A ``models.Graph`` instance.
            source: Station number of the starting station.
            config: Optional ``PathfindingConfig``; defaults to shortest distance.

        Raises:
            ValueError: If ``source`` is not a vertex of ``graph``.
        """
        if not graph.has_vertex(source):
            raise ValueError(f"Source station {source!r} is not in the graph")
        self._graph = graph
        self._source = source
        self._config = config if config is not None else PathfindingConfig()

        self._start_state = (source, None)
        self._state_cost = {self._start_state: 0.0}
        self._state_dist = {self._start_state: 0.0}
        self._state_transfers = {self._start_state: 0}
        self._parent = {}                       # state -> (previous_state, edge)
        self._node_cost = {source: 0.0}         # station -> best cost
        self._best_state = {source: self._start_state}
        self.dist_to = {source: 0.0}
        self._run()

    def _run(self):
        """Dijkstra over (station, line) states using the priority queue."""
        penalty = self._config.transfer_penalty()
        preferred = set(self._config.preferred_lines)
        max_transfers = self._config.max_transfers

        pq = MinPQ()
        pq.insert(0.0, self._start_state)
        while not pq.is_empty():
            cost, state = pq.del_min()
            if cost > self._state_cost.get(state, math.inf):
                continue  # stale queue entry
            node, last_line = state
            for edge in self._graph.adjacent(node):
                neighbour = edge.other(node)
                transfer_here = last_line is not None and edge.line != last_line
                new_transfers = self._state_transfers[state] + (1 if transfer_here else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                step = edge.weight
                if transfer_here:
                    step += penalty
                if preferred and edge.line not in preferred:
                    step += PREFERENCE_PENALTY_M
                new_cost = cost + step

                new_state = (neighbour, edge.line)
                if new_cost < self._state_cost.get(new_state, math.inf):
                    self._state_cost[new_state] = new_cost
                    self._state_dist[new_state] = self._state_dist[state] + edge.weight
                    self._state_transfers[new_state] = new_transfers
                    self._parent[new_state] = (state, edge)
                    pq.insert(new_cost, new_state)
                    if new_cost < self._node_cost.get(neighbour, math.inf):
                        self._node_cost[neighbour] = new_cost
                        self._best_state[neighbour] = new_state
                        self.dist_to[neighbour] = self._state_dist[new_state]

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Reconstruct the best path from the source to ``target``.

        Returns:
            A tuple ``(stations, edges)``: ``stations`` is the list of station
            numbers from source to target (inclusive); ``edges`` is the list of
            ``Edge`` objects traversed, so ``len(edges) == len(stations) - 1``.

        Raises:
            PathNotFoundError: If the target cannot be reached under the
                configured constraints.
        """
        if target not in self._best_state:
            raise PathNotFoundError(f"No path found to station {target!r} under the given constraints")
        chain = []
        edges = []
        state = self._best_state[target]
        while True:
            chain.append(state)
            if state == self._start_state:
                break
            previous, edge = self._parent[state]
            edges.append(edge)
            state = previous
        chain.reverse()
        edges.reverse()
        stations = [node for node, _ in chain]
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes along the path to ``target``."""
        _, edges = self.path_with_edges(target)
        return count_transfers(edges)


def count_transfers(edges):
    """Count line changes between consecutive edges of a path."""
    count = 0
    for previous, current in zip(edges, edges[1:]):
        if previous.line != current.line:
            count += 1
    return count
