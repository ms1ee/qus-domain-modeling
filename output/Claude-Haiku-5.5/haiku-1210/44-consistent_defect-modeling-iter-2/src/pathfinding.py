"""
Shortest-path computation for the subway network.

Dijkstra's algorithm runs over labels of the form ``(station, arriving_line)``
so that line changes (transfers) can be counted exactly. A binary-heap based
``MinPQ`` provides O((V+E) log V) behaviour.

Path modes:
    shortest_distance : minimise total distance (ties broken by transfers)
    least_transfer    : minimise transfers (ties broken by distance)
    comprehensive     : minimise distance + TRANSFER_PENALTY_METERS * transfers
"""

import heapq
import itertools

from models import PathNotFoundError

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Composite-score weight of one transfer, expressed in meters of distance.
TRANSFER_PENALTY_METERS = 3000.0
# Extra cost (meters) added to edges that are not on a preferred line.
LINE_PREFERENCE_PENALTY_METERS = 500.0


class PathfindingConfig:
    """
    Configuration of a path query.

    Attributes:
        mode: One of ``MODES``.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: List of line names that are preferred.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in MODES:
            raise ValueError(f"Unsupported mode '{mode}', expected one of {MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = [line for line in (preferred_lines or []) if line]


class MinPQ:
    """
    Binary-heap min-priority queue.

    Items are ``(key, value)`` pairs; keys must be mutually comparable. A
    monotonically increasing counter breaks ties so values are never compared.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, value):
        """Insert a value with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), value))

    def del_min(self):
        """Remove and return the ``(key, value)`` pair with the smallest key."""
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
        """Return True if the queue has no items."""
        return not self._heap

    def __len__(self):
        return len(self._heap)


class _Label:
    """Best known label for a (station, line) state."""

    __slots__ = ("cost", "distance", "weighted", "transfers", "prev_state", "edge")

    def __init__(self, cost, distance, weighted, transfers, prev_state, edge):
        self.cost = cost              # tuple used for ordering (mode dependent)
        self.distance = distance      # real travelled distance in meters
        self.weighted = weighted      # distance plus line-preference penalties
        self.transfers = transfers    # number of line changes so far
        self.prev_state = prev_state  # predecessor state or None
        self.edge = edge              # edge used to reach this state or None


class ShortestPath:
    """
    Single-source shortest path using Dijkstra's algorithm.

    Args:
        graph: ``models.Graph`` instance.
        source: Station number of the origin.
        config: ``PathfindingConfig``; defaults to shortest-distance mode.

    Attributes:
        dist_to: dict mapping station number to the real distance (meters) of
            the best route found for that station.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise PathNotFoundError(f"Unknown source station '{source}'")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self._labels = {}
        self._best_state = {}
        self._run()

    # -- algorithm ----------------------------------------------------------

    def _cost(self, weighted, transfers):
        """Build the ordering key of a label according to the query mode."""
        mode = self.config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            return (weighted, float(transfers))
        if mode == MODE_LEAST_TRANSFER:
            return (float(transfers), weighted)
        # Comprehensive composite score.
        return (weighted + TRANSFER_PENALTY_METERS * transfers, weighted)

    def _preference_penalty(self, edge):
        """Return the extra cost for using an edge with respect to line preference."""
        preferred = self.config.preferred_lines
        if not preferred or edge.line in preferred:
            return 0.0
        return LINE_PREFERENCE_PENALTY_METERS

    def _run(self):
        """Execute Dijkstra over (station, line) states."""
        start = (self.source, None)
        self._labels[start] = _Label(self._cost(0.0, 0), 0.0, 0.0, 0, None, None)

        pq = MinPQ()
        pq.insert(self._labels[start].cost, start)
        settled = set()
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)

            label = self._labels[state]
            station, line_in = state
            for edge in self.graph.adjacent(station):
                transfers = label.transfers
                if line_in is not None and edge.line != line_in:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue

                next_state = (edge.dest, edge.line)
                if next_state in settled:
                    continue

                distance = label.distance + edge.weight
                weighted = label.weighted + edge.weight + self._preference_penalty(edge)
                cost = self._cost(weighted, transfers)

                old = self._labels.get(next_state)
                if old is None or cost < old.cost:
                    self._labels[next_state] = _Label(
                        cost, distance, weighted, transfers, state, edge
                    )
                    pq.insert(cost, next_state)

        # Pick the best label per station.
        for state, label in self._labels.items():
            station = state[0]
            current = self._best_state.get(station)
            if current is None or label.cost < self._labels[current].cost:
                self._best_state[station] = state
        for station, state in self._best_state.items():
            self.dist_to[station] = self._labels[state].distance

    # -- queries ------------------------------------------------------------

    def has_path_to(self, target):
        """Return True if ``target`` is reachable from the source."""
        return target in self._best_state

    def _require_path(self, target):
        if target not in self._best_state:
            raise PathNotFoundError(
                f"No path found from station '{self.source}' to station '{target}'"
            )
        return self._best_state[target]

    def path_with_edges(self, target):
        """
        Reconstruct the path from the source to ``target`` by backtracking.

        Returns:
            tuple: (list of station numbers in travel order from source to target,
                    list of Edge objects in travel order)

        Raises:
            PathNotFoundError: If the target is unreachable.
        """
        state = self._require_path(target)
        stations = []
        edges = []
        while state is not None:
            stations.append(state[0])
            label = self._labels[state]
            if label.edge is not None:
                edges.append(label.edge)
            state = label.prev_state
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the best path to ``target``."""
        state = self._require_path(target)
        return self._labels[state].transfers
