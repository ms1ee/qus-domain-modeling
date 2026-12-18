"""Shortest path computation (Dijkstra's algorithm) on the subway graph.

Three optimisation modes are supported:
  * shortest_distance - minimise total distance in meters.
  * least_transfer    - minimise the number of line changes, then distance.
  * comprehensive     - minimise a composite score of estimated travel time
                        (distance and transfer penalty), then distance.

Dijkstra's algorithm is run over states of the form (station number, line of
the last edge). This makes transfer counting exact: a transfer is counted each
time the traveller changes from one line to another.

Ties between equal-cost paths are broken in favour of the lines listed in
``PathfindingConfig.preferred_lines``.
"""

import heapq
import itertools

try:
    from fare_calculator import MINUTES_PER_KM, MINUTES_PER_TRANSFER
except ImportError:  # imported as part of the 'src' package
    from src.fare_calculator import MINUTES_PER_KM, MINUTES_PER_TRANSFER

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum allowed number of transfers, or None for no limit.
        preferred_lines: list of line names preferred when costs are tied.
    """

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode {mode!r}; expected one of {VALID_MODES}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []


class MinPQ:
    """Min priority queue implemented on top of a binary heap."""

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()  # insertion order breaks key ties

    def insert(self, key, item):
        """Insert an item with a comparable priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return (key, item) with the smallest key."""
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self):
        """Return the smallest key without removing it."""
        return self._heap[0][0]

    def is_empty(self):
        return not self._heap

    def __len__(self):
        return len(self._heap)


class _Label:
    """Best known label of a search state."""

    __slots__ = ("distance", "transfers", "nonpreferred", "score", "key", "prev", "edge")

    def __init__(self, distance, transfers, nonpreferred, score, key, prev, edge):
        self.distance = distance          # accumulated meters
        self.transfers = transfers        # accumulated transfers
        self.nonpreferred = nonpreferred  # edges on non-preferred lines
        self.score = score                # composite time score (minutes)
        self.key = key                    # comparison key for the current mode
        self.prev = prev                  # predecessor state
        self.edge = edge                  # edge used to reach this state


class ShortestPath:
    """Single-source optimal path search.

    Args:
        graph: the Graph to search.
        source: station number of the starting station.
        config: PathfindingConfig (defaults to shortest-distance mode).

    Attributes:
        dist_to: dict mapping station number -> distance (meters) of the best
            path found for that station under the configured mode.
    """

    def __init__(self, graph, source, config=None):
        if graph.name_of(source) is None:
            raise ValueError(f"Unknown source station number: {source!r}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._labels = {}        # state (station, line) -> _Label
        self._best_state = {}    # station number -> best state
        self._run()

    # ------------------------------------------------------------------
    # Core algorithm
    # ------------------------------------------------------------------
    def _make_key(self, distance, transfers, nonpreferred, score):
        """Build the lexicographic comparison key for the active mode."""
        mode = self.config.mode
        if mode == "shortest_distance":
            return (distance, nonpreferred)
        if mode == "least_transfer":
            return (transfers, distance, nonpreferred)
        # comprehensive: composite score, then non-preferred lines, then distance
        return (score, nonpreferred, distance)

    def _run(self):
        """Dijkstra's algorithm using a heap-based priority queue."""
        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        start_state = (self.source, None)
        start_key = self._make_key(0.0, 0, 0, 0.0)
        self._labels[start_state] = _Label(0.0, 0, 0, 0.0, start_key, None, None)

        pq = MinPQ()
        pq.insert(start_key, start_state)
        done = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in done:
                continue
            done.add(state)

            label = self._labels[state]
            node, line = state

            for edge in self.graph.adjacent(node):
                transfer = 1 if (line is not None and edge.line != line) else 0
                transfers = label.transfers + transfer
                if max_transfers is not None and transfers > max_transfers:
                    continue

                nxt = (edge.dest, edge.line)
                if nxt in done:
                    continue

                distance = label.distance + edge.distance
                nonpreferred = label.nonpreferred + (
                    1 if preferred and edge.line not in preferred else 0)
                score = (label.score
                         + edge.distance / 1000.0 * MINUTES_PER_KM
                         + transfer * MINUTES_PER_TRANSFER)
                key = self._make_key(distance, transfers, nonpreferred, score)

                old = self._labels.get(nxt)
                if old is None or key < old.key:
                    self._labels[nxt] = _Label(distance, transfers, nonpreferred,
                                               score, key, state, edge)
                    pq.insert(key, nxt)

        # Choose the best state for every station.
        for state, label in self._labels.items():
            node = state[0]
            best = self._best_state.get(node)
            if best is None or label.key < self._labels[best].key:
                self._best_state[node] = state
        for node, state in self._best_state.items():
            self.dist_to[node] = self._labels[state].distance

    # ------------------------------------------------------------------
    # Query interface
    # ------------------------------------------------------------------
    def has_path_to(self, target):
        """Return True if the target station is reachable under the constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Reconstruct the path from the source to ``target``.

        Returns:
            (stations, edges) where ``stations`` is the list of station numbers
            ordered from the source to the target, and ``edges`` is the list of
            Edge objects traversed in the same order. For the source itself the
            station list is [source] and the edge list is empty. Both lists are
            empty when the target is unreachable.
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []

        stations = []
        edges = []
        current = state
        while current is not None:
            label = self._labels[current]
            stations.append(current[0])
            if label.prev is None:
                break
            edges.append(label.edge)
            current = label.prev
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line transfers on the best path to target (0 if unreachable)."""
        state = self._best_state.get(target)
        if state is None:
            return 0
        return self._labels[state].transfers
