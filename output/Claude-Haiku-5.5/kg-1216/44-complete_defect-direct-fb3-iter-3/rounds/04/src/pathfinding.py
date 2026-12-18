"""Shortest-path computation for the subway network.

The search runs Dijkstra's algorithm over labelled states
``(station, line_of_last_edge, transfers_so_far)``. Tracking the transfer
count inside the state allows the search to honour the maximum transfer limit
and to optimise for minimum transfers, while the priority queue keeps the
complexity at O((V + E) log V) per transfer layer.
"""

import heapq
import itertools

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance (meters) added per transfer in comprehensive mode.
TRANSFER_PENALTY_M = 1000.0
# Equivalent distance (meters) added per edge not on a preferred line.
PREFERENCE_PENALTY_M = 300.0
# Transfer limit used internally when the user does not set one. It keeps the
# search space finite (and fast) on dense networks.
DEFAULT_TRANSFER_SEARCH_LIMIT = 10


def normalize_line_name(name) -> str:
    """Normalize a line name for case- and whitespace-insensitive comparison."""
    return "".join(str(name).split()).lower()


class PathfindingConfig:
    """Query settings for path calculation.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: List of line names the route should prefer.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode {mode!r}; expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []

    def has_preference(self) -> bool:
        """Return True if line preferences are configured."""
        return bool(self.preferred_lines)

    def is_preferred(self, line) -> bool:
        """Return True if ``line`` is one of the preferred lines."""
        if not self.preferred_lines:
            return True
        targets = {normalize_line_name(name) for name in self.preferred_lines}
        return normalize_line_name(line) in targets

    def transfer_limit(self) -> int:
        """Transfer bound used by the search."""
        if self.max_transfers is None:
            return DEFAULT_TRANSFER_SEARCH_LIMIT
        return self.max_transfers

    def __repr__(self):
        return (f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
                f"preferred_lines={self.preferred_lines!r})")


class MinPQ:
    """Binary min-priority queue (heap based).

    Items are ordered by key; ties are broken by insertion order so values are
    never compared directly.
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
            raise IndexError("priority queue underflow")
        key, _, value = heapq.heappop(self._heap)
        return key, value

    def min(self):
        """Return ``(key, value)`` with the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, value = self._heap[0]
        return key, value

    def is_empty(self) -> bool:
        """Return True if the queue has no items."""
        return not self._heap

    def size(self) -> int:
        """Number of items in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)


class _Label:
    """Best known information for one search state."""

    __slots__ = ("key", "distance", "penalty", "transfers", "prev", "edge", "done")

    def __init__(self, key, distance, penalty, transfers, prev, edge):
        self.key = key              # comparison key according to the mode
        self.distance = distance    # real accumulated distance in meters
        self.penalty = penalty      # accumulated preference penalty (not a real distance)
        self.transfers = transfers  # number of line changes so far
        self.prev = prev            # previous state tuple, None for the source
        self.edge = edge            # Edge used to reach this state, None for the source
        self.done = False           # True once finalised by Dijkstra


class ShortestPath:
    """Dijkstra-based path search from a single source station.

    Attributes:
        dist_to: Mapping from station number to the real travelled distance
            (meters) of the best route found to that station.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Unknown source station number: {source!r}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._labels = {}       # state -> _Label
        self._best_state = {}   # station number -> first finalised state at that station
        self._search()

    # ----- cost model ----------------------------------------------------------
    def _cost_key(self, distance, transfers, penalty):
        """Build the Dijkstra priority key for a label according to the mode."""
        total = distance + penalty
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, total)
        if mode == MODE_COMPREHENSIVE:
            return (total + TRANSFER_PENALTY_M * transfers,)
        return (total, transfers)

    # ----- search ----------------------------------------------------------------
    def _search(self):
        limit = self.config.transfer_limit()
        use_preference = self.config.has_preference()

        start_state = (self.source, None, 0)
        start_label = _Label(self._cost_key(0.0, 0, 0.0), 0.0, 0.0, 0, None, None)
        self._labels[start_state] = start_label

        pq = MinPQ()
        pq.insert(start_label.key, start_state)

        while not pq.is_empty():
            _key, state = pq.del_min()
            label = self._labels[state]
            if label.done:
                continue
            label.done = True

            node, line, transfers = state
            if node not in self.dist_to:
                # The first finalised state of a station has the smallest key.
                self.dist_to[node] = label.distance
                self._best_state[node] = state

            for edge in self.graph.adj(node):
                neighbour = edge.other(node)
                changes = 1 if (line is not None and edge.line != line) else 0
                new_transfers = transfers + changes
                if new_transfers > limit:
                    continue

                new_distance = label.distance + edge.weight
                penalty = label.penalty
                if use_preference and not self.config.is_preferred(edge.line):
                    penalty += PREFERENCE_PENALTY_M

                key = self._cost_key(new_distance, new_transfers, penalty)
                next_state = (neighbour, edge.line, new_transfers)
                existing = self._labels.get(next_state)
                if existing is not None and (existing.done or existing.key <= key):
                    continue

                self._labels[next_state] = _Label(
                    key, new_distance, penalty, new_transfers, state, edge)
                pq.insert(key, next_state)

    # ----- queries ---------------------------------------------------------------
    def has_path_to(self, target) -> bool:
        """Return True if ``target`` is reachable from the source."""
        return target in self._best_state

    def distance_to(self, target) -> float:
        """Real distance (meters) to ``target``; ``float('inf')`` if unreachable."""
        return self.dist_to.get(target, float("inf"))

    def get_transfer_count(self, target) -> int:
        """Number of transfers on the best route to ``target`` (0 if unreachable)."""
        state = self._best_state.get(target)
        if state is None:
            return 0
        return self._labels[state].transfers

    def path_with_edges(self, target):
        """Reconstruct the best route to ``target``.

        Returns:
            A tuple ``(nodes, edges)``: ``nodes`` is the list of station numbers
            from source to target inclusive, ``edges`` is the list of Edge
            objects used between consecutive stations. Both are empty if the
            target is unreachable.
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []

        nodes = []
        edges = []
        current = state
        while current is not None:
            label = self._labels[current]
            nodes.append(current[0])
            if label.edge is not None:
                edges.append(label.edge)
            current = label.prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges
