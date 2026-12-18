"""Path calculation for the subway network.

Implements Dijkstra's algorithm over a state space of
``(station, arriving line, transfers-so-far)`` so that transfers can be
counted exactly. A binary-heap priority queue (``MinPQ``) drives the search,
giving O((V+E) log V) behaviour on the station graph.

Supported optimisation modes:
    shortest_distance: minimise total distance (meters).
    least_transfer:    minimise number of transfers, then distance.
    comprehensive:     minimise a composite score equal to the estimated
                       travel time (1.5 min per km + 5 min per transfer).
"""

import heapq
import itertools


MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Extra cost (in meters) added to every edge that is not on a preferred line.
NON_PREFERRED_PENALTY_M = 1000
# Primary weight of one transfer in the least-transfer mode (lexicographic).
TRANSFER_PRIMARY_WEIGHT = 1e9
# Parameters of the composite score in the comprehensive mode.
COMPREHENSIVE_MINUTES_PER_KM = 1.5
COMPREHENSIVE_MINUTES_PER_TRANSFER = 5.0


class PathNotFoundError(Exception):
    """Raised when no path satisfying the constraints exists."""


class MinPQ:
    """Min priority queue implemented on top of a binary heap.

    Items with equal keys are returned in insertion order.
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
            IndexError: if the queue is empty.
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

    def is_empty(self):
        """Return True if the queue has no items."""
        return not self._heap

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of ``MODES``.
        max_transfers: maximum allowed number of transfers, or None for no limit.
        preferred_lines: list of preferred line names. Edges on other lines are
            penalised. An empty list means no preference.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None,
                 preferred_lines=None):
        if mode not in MODES:
            raise ValueError(f"Unknown mode '{mode}'. Choose from {', '.join(MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])

    def is_preferred(self, line):
        """Return True if ``line`` is acceptable under the line preference."""
        return not self.preferred_lines or line in self.preferred_lines

    def __repr__(self):
        return (f"PathfindingConfig(mode={self.mode!r}, "
                f"max_transfers={self.max_transfers!r}, "
                f"preferred_lines={self.preferred_lines!r})")


class PathResult:
    """Result of a path query.

    Attributes:
        station_numbers: station numbers ordered from the target back to the
            source (end -> start).
        edges: edges ordered in the same backtracking order; ``edges[i]``
            travels from ``station_numbers[i + 1]`` to ``station_numbers[i]``.
        distance: total distance in meters.
        transfer_count: number of line changes along the path.
    """

    def __init__(self, station_numbers, edges, distance, transfer_count):
        self.station_numbers = station_numbers
        self.edges = edges
        self.distance = distance
        self.transfer_count = transfer_count


class ShortestPath:
    """Dijkstra's algorithm from a single source station.

    Attributes:
        dist_to: mapping from station number to the total distance (meters)
            of the best path found to that station.
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self._score = {}
        self._distance = {}
        self._transfers = {}
        self._prev = {}
        self._best = {}
        self._transfer_of = {}
        self._run()

    def _increment(self, effective_distance, transfer):
        """Cost added by one edge under the configured mode."""
        mode = self.config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            return effective_distance
        if mode == MODE_LEAST_TRANSFER:
            return transfer * TRANSFER_PRIMARY_WEIGHT + effective_distance
        # comprehensive composite score (estimated minutes)
        return (COMPREHENSIVE_MINUTES_PER_KM * effective_distance / 1000.0
                + transfer * COMPREHENSIVE_MINUTES_PER_TRANSFER)

    def _make_state(self, vertex, line, transfers):
        """Build a search state. Transfer counts are part of the state only
        when a transfer limit is set, which keeps the state space small."""
        if self.config.max_transfers is None:
            return (vertex, line, 0)
        return (vertex, line, transfers)

    def _run(self):
        """Execute Dijkstra's algorithm with lazy deletion in the MinPQ."""
        start = (self.source, None, 0)
        self._score[start] = 0.0
        self._transfers[start] = 0
        self._distance[start] = 0
        self._prev[start] = None

        pq = MinPQ()
        pq.insert(0.0, start)
        settled = set()
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            vertex, line, _ = state
            current_score = self._score[state]
            current_transfers = self._transfers[state]

            for edge in self.graph.adj(vertex):
                transfer = 1 if (line is not None and edge.line != line) else 0
                new_transfers = current_transfers + transfer
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                penalty = 0 if self.config.is_preferred(edge.line) else NON_PREFERRED_PENALTY_M
                new_state = self._make_state(edge.dest, edge.line, new_transfers)
                if new_state in settled:
                    continue
                new_score = current_score + self._increment(edge.distance + penalty, transfer)
                if new_state not in self._score or new_score < self._score[new_state]:
                    self._score[new_state] = new_score
                    self._transfers[new_state] = new_transfers
                    self._distance[new_state] = self._distance[state] + edge.distance
                    self._prev[new_state] = (state, edge)
                    pq.insert(new_score, new_state)

        # Pick the best state for every station.
        for state, score in self._score.items():
            vertex = state[0]
            if vertex not in self._best or score < self._score[self._best[vertex]]:
                self._best[vertex] = state
        for vertex, state in self._best.items():
            self.dist_to[vertex] = self._distance[state]
            self._transfer_of[vertex] = self._transfers[state]

    def has_path_to(self, target):
        """Return True if ``target`` is reachable from the source."""
        return target in self._best

    def path_with_edges(self, target):
        """Reconstruct the path from the source to ``target`` by backtracking.

        Returns:
            (stations, edges): ``stations`` lists station numbers from the target
            back to the source; ``edges`` lists the traversed edges in the same
            backtracking order.

        Raises:
            PathNotFoundError: if the target is unreachable under the constraints.
        """
        state = self._best.get(target)
        if state is None:
            raise PathNotFoundError(f"No path found to station {target}")
        stations = []
        edges = []
        current = state
        while True:
            stations.append(current[0])
            link = self._prev[current]
            if link is None:
                break
            previous_state, edge = link
            edges.append(edge)
            current = previous_state
        return stations, edges

    def get_transfer_count(self, target):
        """Number of transfers on the best path to ``target``."""
        if target not in self._transfer_of:
            raise PathNotFoundError(f"No path found to station {target}")
        return self._transfer_of[target]


def compute_route(graph, source, target, config=None):
    """Compute the optimal route between two station numbers.

    Args:
        graph: the subway ``Graph``.
        source: station number of the origin.
        target: station number of the destination.
        config: ``PathfindingConfig`` (defaults to shortest distance).

    Returns:
        PathResult describing the route.

    Raises:
        PathNotFoundError: if no route satisfies the constraints.
    """
    shortest = ShortestPath(graph, source, config)
    stations, edges = shortest.path_with_edges(target)
    return PathResult(
        station_numbers=stations,
        edges=edges,
        distance=shortest.dist_to[target],
        transfer_count=shortest.get_transfer_count(target),
    )
