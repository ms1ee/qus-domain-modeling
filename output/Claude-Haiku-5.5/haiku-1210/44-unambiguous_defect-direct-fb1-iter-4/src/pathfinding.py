"""Shortest path computation using Dijkstra's algorithm with a binary-heap priority queue.

Search states are pairs (station number, line of the arriving connection). This
allows transfers (line changes) to be counted exactly, which is required for the
minimum-transfer and comprehensive modes, the transfer limit, and line preference.
"""

import heapq
import itertools

from models import Edge  # noqa: F401  (re-exported type used in docs/interfaces)

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Comprehensive mode: equivalent distance cost (meters) added per transfer.
TRANSFER_PENALTY_M = 1500
# Extra cost (meters) added to every edge that is not on a preferred line.
PREFERENCE_PENALTY_M = 1000


class MinPQ:
    """Min priority queue implemented on top of the binary heap in ``heapq``.

    Insert and delete-min run in O(log n). Ties on the key are broken by
    insertion order, so values never need to be comparable.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, value):
        """Insert ``value`` with priority ``key``."""
        heapq.heappush(self._heap, (key, next(self._counter), value))

    def del_min(self):
        """Remove and return the ``(key, value)`` pair with the smallest key."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, value = heapq.heappop(self._heap)
        return key, value

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self):
        """Return True when the queue holds no items."""
        return not self._heap

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: one of MODES ("shortest_distance", "least_transfer", "comprehensive").
        max_transfers: maximum allowed number of transfers, or None for no limit.
        preferred_lines: list of line names that are preferred (others are penalized).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in MODES:
            raise ValueError(f"unknown mode {mode!r}; expected one of {MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers cannot be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class ShortestPath:
    """Dijkstra-based shortest path search from a single source station.

    Attributes:
        dist_to: dict station number -> actual travelled distance (meters) of the
            selected path to that station.
        transfers_to: dict station number -> number of transfers on the selected path.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_node(source):
            raise ValueError(f"unknown source node {source!r}")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self.transfers_to = {}
        self._best_state = {}   # node -> best search state reaching it
        self._cost = {}         # state -> priority key
        self._costd = {}        # state -> accumulated cost distance (with penalties)
        self._meters = {}       # state -> accumulated real distance in meters
        self._transfers = {}    # state -> accumulated transfers
        self._edge_to = {}      # state -> (previous state, edge used)
        self._run()

    def _key(self, transfers, cost_distance):
        """Build the priority key according to the configured mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, cost_distance)
        if mode == MODE_COMPREHENSIVE:
            return cost_distance + TRANSFER_PENALTY_M * transfers
        return cost_distance

    def _run(self):
        """Run Dijkstra's algorithm over (station, line) states."""
        start = (self.source, None)
        self._cost[start] = self._key(0, 0)
        self._costd[start] = 0
        self._meters[start] = 0
        self._transfers[start] = 0

        pq = MinPQ()
        pq.insert(self._cost[start], start)
        settled = set()
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            node, line = state
            base_costd = self._costd[state]
            base_meters = self._meters[state]
            base_transfers = self._transfers[state]

            for other, edge in self.graph.neighbors(node):
                transfers = base_transfers
                if line is not None and edge.line != line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue
                new_state = (other, edge.line)
                if new_state in settled:
                    continue
                penalty = PREFERENCE_PENALTY_M if preferred and edge.line not in preferred else 0
                new_costd = base_costd + edge.weight + penalty
                new_key = self._key(transfers, new_costd)
                old_key = self._cost.get(new_state)
                if old_key is None or new_key < old_key:
                    self._cost[new_state] = new_key
                    self._costd[new_state] = new_costd
                    self._meters[new_state] = base_meters + edge.distance
                    self._transfers[new_state] = transfers
                    self._edge_to[new_state] = (state, edge)
                    pq.insert(new_key, new_state)

        # Select the best settled state for every reachable station.
        for state in settled:
            node = state[0]
            current = self._best_state.get(node)
            if current is None or self._cost[state] < self._cost[current]:
                self._best_state[node] = state
        for node, state in self._best_state.items():
            self.dist_to[node] = self._meters[state]
            self.transfers_to[node] = self._transfers[state]

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the current configuration."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the path from the source to ``target``.

        Returns:
            (list of station numbers from source to target, list of Edge objects
            in traversal order). Both are empty lists if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        nodes = []
        edges = []
        while state in self._edge_to:
            previous, edge = self._edge_to[state]
            nodes.append(state[0])
            edges.append(edge)
            state = previous
        nodes.append(self.source)
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of transfers on the path to ``target``.

        Raises:
            ValueError: if ``target`` is unreachable.
        """
        if target not in self.transfers_to:
            raise ValueError(f"node {target!r} is not reachable from the source")
        return self.transfers_to[target]
