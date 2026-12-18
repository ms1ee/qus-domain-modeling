"""Shortest path computation over the subway graph.

The search is Dijkstra's algorithm running on a state space of
``(station, line of the arriving edge)`` pairs. This makes transfers
detectable: moving from one line to another at a station is a transfer.
A binary-heap priority queue (``MinPQ``) keeps the complexity at
O((V+E) log V) for the usual case.

Three query modes are supported:
    shortest_distance: minimise total distance (meters).
    least_transfer:    minimise the number of transfers, then distance.
    comprehensive:     minimise distance plus a penalty per transfer.

Optional settings:
    max_transfers:   prune any route that needs more transfers.
    preferred_lines: edges on other lines receive a soft distance penalty,
                     so preferred lines are chosen when reasonable.
"""

import heapq
import itertools

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance (meters) added per transfer in comprehensive mode.
TRANSFER_PENALTY_M = 1000
# Equivalent distance (meters) added for each edge outside preferred lines.
PREFERENCE_PENALTY_M = 300


class MinPQ:
    """Min priority queue backed by ``heapq`` (binary heap).

    Items are (key, value) pairs; a monotonically increasing counter breaks
    ties so that values are never compared directly.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, value):
        """Insert ``value`` with priority ``key``."""
        heapq.heappush(self._heap, (key, next(self._counter), value))

    def del_min(self):
        """Remove and return the (key, value) pair with the smallest key."""
        if not self._heap:
            raise IndexError("priority queue underflow")
        key, _, value = heapq.heappop(self._heap)
        return key, value

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    def size(self):
        """Return the number of items in the queue."""
        return len(self._heap)


class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []

    def validate(self):
        """Raise ValueError if the configuration is inconsistent."""
        if self.mode not in VALID_MODES:
            raise ValueError(f"Unknown path mode: {self.mode!r}")
        if self.max_transfers is not None:
            if not isinstance(self.max_transfers, int) or self.max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")


class _Label:
    """Best known information for a search state."""

    __slots__ = ("cost", "distance", "penalty", "transfers")

    def __init__(self, cost, distance, penalty, transfers):
        self.cost = cost
        self.distance = distance
        self.penalty = penalty
        self.transfers = transfers


class ShortestPath:
    """Single-source shortest path computed with Dijkstra's algorithm.

    Attributes:
        dist_to: dict mapping station number to the actual travelled distance
            in meters along the chosen path.
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.config.validate()
        if not self.graph.has_vertex(source):
            raise ValueError(f"Source station {source} is not in the graph")

        self.dist_to = {}
        self.transfers_to = {}
        self._labels = {}
        self._prev = {}
        self._node_state = {}
        self._run()

    # ----- cost model --------------------------------------------------------
    def _preference_penalty(self, edge):
        """Soft penalty for using an edge outside the preferred lines."""
        preferred = self.config.preferred_lines
        if not preferred or edge.line in preferred:
            return 0
        return PREFERENCE_PENALTY_M

    def _cost(self, distance, penalty, transfers):
        """Build the comparable cost tuple for the configured mode."""
        weighted = distance + penalty
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, weighted)
        if mode == MODE_COMPREHENSIVE:
            return (weighted + TRANSFER_PENALTY_M * transfers, distance)
        return (weighted, transfers)

    # ----- Dijkstra ----------------------------------------------------------
    def _run(self):
        """Run Dijkstra's algorithm over (station, line) states."""
        cfg = self.config
        start_state = (self.source, None)
        self._labels[start_state] = _Label(self._cost(0, 0, 0), 0, 0, 0)
        self._prev[start_state] = None

        pq = MinPQ()
        pq.insert(self._labels[start_state].cost, start_state)
        done = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in done:
                continue
            done.add(state)

            node, line = state
            label = self._labels[state]

            # The first finalised state of a station is its optimal state.
            if node not in self._node_state:
                self._node_state[node] = state
                self.dist_to[node] = label.distance
                self.transfers_to[node] = label.transfers

            for edge in self.graph.adjacent(node):
                nxt = edge.other(node)
                transfers = label.transfers
                if line is not None and edge.line != line:
                    transfers += 1
                if cfg.max_transfers is not None and transfers > cfg.max_transfers:
                    continue

                nstate = (nxt, edge.line)
                if nstate in done:
                    continue

                distance = label.distance + edge.weight
                penalty = label.penalty + self._preference_penalty(edge)
                cost = self._cost(distance, penalty, transfers)

                old = self._labels.get(nstate)
                if old is None or cost < old.cost:
                    self._labels[nstate] = _Label(cost, distance, penalty, transfers)
                    self._prev[nstate] = (state, edge)
                    pq.insert(cost, nstate)

    # ----- queries -----------------------------------------------------------
    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the configuration."""
        return target in self._node_state

    def path_with_edges(self, target):
        """Return the path to ``target`` as (station numbers, edges).

        The station list starts with the source and ends with the target.
        The edge list has one entry fewer than the station list. If the
        target is unreachable, ``([], [])`` is returned.
        """
        if target not in self._node_state:
            return [], []

        state = self._node_state[target]
        nodes = [target]
        edges = []
        while self._prev[state] is not None:
            prev_state, edge = self._prev[state]
            edges.append(edge)
            nodes.append(prev_state[0])
            state = prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to ``target``."""
        return self.transfers_to.get(target, 0)
