"""Shortest-path computation for the subway network.

The search runs Dijkstra's algorithm over *station-line states*: a state is a
pair ``(station number, line name)`` meaning "the passenger is at this station
riding this line". Riding an edge keeps the state's line; changing lines at a
transfer station moves to another state of the same station and increments the
transfer counter. This makes transfer counting exact and lets the three query
modes (shortest distance, minimum transfers, comprehensive) share one search.

Priority queue: a binary heap (``heapq``), giving O((V+E) log V) behaviour.
"""

import heapq
import itertools

from errors import PathNotFoundError

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Cost (in meter-equivalents) added per transfer.
# least_transfer: large enough that one transfer outweighs any realistic distance.
LEAST_TRANSFER_WEIGHT = 1.0e7
# comprehensive: 5 minutes of transfer time expressed in meters at 1.5 min/km.
COMPREHENSIVE_TRANSFER_WEIGHT = 5.0 / 1.5 * 1000.0
# Extra cost (meter-equivalents) for riding a line that is not preferred.
LINE_PREFERENCE_PENALTY = 2000.0

_NO_LINE = ""
_INF = float("inf")


class MinPQ:
    """Min priority queue implemented on a binary heap.

    Items with equal keys are served in insertion order, and items themselves
    are never compared, so any hashable/unhashable payload is supported.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert an item with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return ``(key, item)`` with the smallest key."""
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("min_key from an empty priority queue")
        return self._heap[0][0]

    def is_empty(self) -> bool:
        return not self._heap

    def __len__(self) -> int:
        return len(self._heap)


class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: one of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: maximum allowed number of transfers, or None for no limit.
        preferred_lines: list of line names passengers prefer; riding any other
            line adds a penalty. An empty list means no preference.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []

    def validate(self):
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in VALID_MODES:
            raise ValueError(f"Unknown path mode '{self.mode}'")
        if self.max_transfers is not None:
            if isinstance(self.max_transfers, bool) or not isinstance(self.max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if self.max_transfers < 0:
                raise ValueError("max_transfers cannot be negative")


class ShortestPath:
    """Single-source shortest paths over a ``Graph`` (Dijkstra with a priority queue).

    Attributes:
        graph: the ``Graph`` searched.
        source: station number of the origin.
        config: the ``PathfindingConfig`` in use.
        dist_to: dict mapping reachable station number -> total distance in meters
            of the selected path.
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.config.validate()
        if source not in graph.adj:
            raise ValueError(f"Source station {source!r} is not part of the graph")

        self.dist_to = {}
        self._best_state = {}
        self._prev = {}
        self._lines_cache = {}
        self._run()

    # ------------------------------------------------------------------
    # Cost model helpers
    # ------------------------------------------------------------------
    def _lines(self, number):
        if number not in self._lines_cache:
            self._lines_cache[number] = self.graph.lines_at(number)
        return self._lines_cache[number]

    def _line_penalty(self, line) -> float:
        if self.config.preferred_lines and line not in self.config.preferred_lines:
            return LINE_PREFERENCE_PENALTY
        return 0.0

    def _transfer_weight(self) -> float:
        if self.config.mode == MODE_LEAST_TRANSFER:
            return LEAST_TRANSFER_WEIGHT
        if self.config.mode == MODE_COMPREHENSIVE:
            return COMPREHENSIVE_TRANSFER_WEIGHT
        return 0.0

    # ------------------------------------------------------------------
    # Dijkstra over station-line states
    # ------------------------------------------------------------------
    def _relax(self, state, key, predecessor, best, pq):
        current = best.get(state)
        if current is None or key < current:
            best[state] = key
            self._prev[state] = predecessor
            pq.insert(key, state)

    def _run(self):
        """Execute Dijkstra's algorithm.

        Keys are tuples ``(score, transfers, distance)`` so that ties are broken
        by fewer transfers and then by shorter distance.
        """
        best = {}
        pq = MinPQ()
        self._prev = {}

        start_lines = self._lines(self.source) or [_NO_LINE]
        for line in start_lines:
            state = (self.source, line)
            key = (0.0, 0, 0.0)
            best[state] = key
            self._prev[state] = None
            pq.insert(key, state)

        max_transfers = self.config.max_transfers
        transfer_weight = self._transfer_weight()

        while not pq.is_empty():
            key, state = pq.del_min()
            if best.get(state) != key:
                continue  # stale queue entry
            score, transfers, distance = key
            station, line = state

            # Ride: follow a connection of the line currently being ridden.
            if line != _NO_LINE:
                for edge in self.graph.neighbors(station):
                    if edge.line != line:
                        continue
                    new_key = (score + edge.distance + self._line_penalty(line),
                               transfers,
                               distance + edge.distance)
                    self._relax((edge.dest, line), new_key, (state, edge), best, pq)

            # Transfer: switch to another line serving the same station.
            if max_transfers is None or transfers + 1 <= max_transfers:
                for other_line in self._lines(station):
                    if other_line == line:
                        continue
                    new_key = (score + transfer_weight, transfers + 1, distance)
                    self._relax((station, other_line), new_key, (state, None), best, pq)

        # Select the best state for every station.
        for state, key in best.items():
            station = state[0]
            current = self._best_state.get(station)
            if current is None or key < best[current]:
                self._best_state[station] = state
        self.dist_to = {station: best[state][2] for station, state in self._best_state.items()}

    # ------------------------------------------------------------------
    # Public query API
    # ------------------------------------------------------------------
    def has_path_to(self, target) -> bool:
        """Return True if the target station is reachable under the current configuration."""
        return target in self.dist_to

    def path_with_edges(self, target):
        """Return the station sequence and the traversed edges from source to target.

        Returns:
            (list of station numbers, list of Edge). The station list has one
            more element than the edge list; for source == target it is
            ``[source]`` and the edge list is empty.

        Raises:
            PathNotFoundError: if the target is unreachable.
        """
        if not self.has_path_to(target):
            raise PathNotFoundError(f"No route found to station {target!r}")

        edges = []
        state = self._best_state[target]
        while True:
            predecessor = self._prev.get(state)
            if predecessor is None:
                break
            previous_state, edge = predecessor
            if edge is not None:
                edges.append(edge)
            state = previous_state
        edges.reverse()

        if edges:
            stations = [edges[0].source] + [edge.dest for edge in edges]
        else:
            stations = [self.source]
        return stations, edges

    def get_transfer_count(self, target) -> int:
        """Return the number of line changes along the path to the target."""
        _, edges = self.path_with_edges(target)
        transfers = 0
        for previous, current in zip(edges, edges[1:]):
            if previous.line != current.line:
                transfers += 1
        return transfers
