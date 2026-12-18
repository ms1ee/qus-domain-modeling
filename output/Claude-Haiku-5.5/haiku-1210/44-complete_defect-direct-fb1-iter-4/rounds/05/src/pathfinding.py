"""Shortest-path computation over the subway graph.

The search runs Dijkstra's algorithm on states ``(station, current_line)``
so that line changes (transfers) can be counted and constrained. Priorities
are kept in a binary-heap based priority queue (``MinPQ``), giving
O((V + E) log V) behaviour for the search.
"""

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance (meters) charged per transfer in comprehensive mode.
TRANSFER_PENALTY_M = 2000
# Equivalent distance (meters) charged per segment on non-preferred lines.
PREFERENCE_PENALTY_M = 500


class PathNotFoundError(Exception):
    """Raised when no path satisfies the query constraints."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``MODES``.
        max_transfers: Maximum number of allowed transfers, or None for no limit.
        preferred_lines: List of line names that are preferred when routing.
    """

    def __init__(self):
        self.mode = MODE_SHORTEST_DISTANCE
        self.max_transfers = None
        self.preferred_lines = []

    def validate(self):
        """Normalize the configuration; raise ValueError only for unusable values.

        ``preferred_lines`` may be None, a single string, or any iterable of
        strings; it is normalized to a list. ``mode`` None falls back to the
        default mode.
        """
        if self.mode is None:
            self.mode = MODE_SHORTEST_DISTANCE
        if self.mode not in MODES:
            raise ValueError(f"unknown path mode: {self.mode!r}")
        if self.max_transfers is not None:
            if isinstance(self.max_transfers, bool):
                raise ValueError("max_transfers must be a non-negative integer")
            try:
                self.max_transfers = int(self.max_transfers)
            except (TypeError, ValueError) as exc:
                raise ValueError("max_transfers must be a non-negative integer") from exc
            if self.max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        if self.preferred_lines is None:
            self.preferred_lines = []
        elif isinstance(self.preferred_lines, str):
            self.preferred_lines = [self.preferred_lines]
        else:
            self.preferred_lines = list(self.preferred_lines)


class MinPQ:
    """Binary min-heap priority queue of (key, item) pairs.

    Keys are compared with ``<``; items are never compared.
    """

    def __init__(self):
        self._keys = []
        self._items = []

    def __len__(self):
        return len(self._keys)

    def is_empty(self):
        return not self._keys

    def push(self, key, item):
        self._keys.append(key)
        self._items.append(item)
        self._swim(len(self._keys) - 1)

    def min_key(self):
        if self.is_empty():
            raise IndexError("priority queue is empty")
        return self._keys[0]

    def min_item(self):
        if self.is_empty():
            raise IndexError("priority queue is empty")
        return self._items[0]

    def pop(self):
        """Remove and return the (key, item) pair with the smallest key."""
        if self.is_empty():
            raise IndexError("priority queue is empty")
        key, item = self._keys[0], self._items[0]
        last = len(self._keys) - 1
        self._swap(0, last)
        self._keys.pop()
        self._items.pop()
        if self._keys:
            self._sink(0)
        return key, item

    def _swim(self, k):
        while k > 0:
            parent = (k - 1) // 2
            if self._keys[k] < self._keys[parent]:
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sink(self, k):
        n = len(self._keys)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._keys[child + 1] < self._keys[child]:
                child += 1
            if self._keys[child] < self._keys[k]:
                self._swap(k, child)
                k = child
            else:
                break

    def _swap(self, i, j):
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._items[i], self._items[j] = self._items[j], self._items[i]


class ShortestPath:
    """Dijkstra-based path finder from a single source station.

    Each search state is ``(station_number, line_of_last_edge)``. Costs are
    tuples that depend on the mode:
      - shortest_distance: (distance + preference penalty,)
      - least_transfer:    (transfers, distance + preference penalty)
      - comprehensive:     (distance + preference penalty + TRANSFER_PENALTY_M * transfers,)

    Attributes:
        dist_to: dict mapping station number to the real travelled distance (m)
            of the best path found to that station.
        transfers_to: dict mapping station number to the number of transfers
            on the best path found to that station.
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.config.validate()

        self.dist_to = {}
        self.transfers_to = {}
        self._labels = {}      # state -> (distance, transfers, penalty)
        self._costs = {}       # state -> cost tuple
        self._edge_to = {}     # state -> (previous_state, edge)
        self._best_state = {}  # station -> best state
        self._run()

    def _cost(self, label):
        distance, transfers, penalty = label
        mode = self.config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            return (distance + penalty,)
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, distance + penalty)
        return (distance + penalty + TRANSFER_PENALTY_M * transfers,)

    def _run(self):
        max_transfers = self.config.max_transfers
        prefs = set(self.config.preferred_lines or [])

        start_state = (self.source, None)
        start_label = (0, 0, 0)
        self._labels[start_state] = start_label
        self._costs[start_state] = self._cost(start_label)

        pq = MinPQ()
        pq.push(self._costs[start_state], start_state)
        settled = set()

        while not pq.is_empty():
            _, state = pq.pop()
            if state in settled:
                continue
            settled.add(state)
            node, line = state
            distance, transfers, penalty = self._labels[state]

            for edge in self.graph.adjacent(node):
                nxt = edge.other(node)
                new_transfers = transfers
                if line is not None and edge.line != line:
                    new_transfers += 1
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                edge_penalty = 0
                if prefs and edge.line not in prefs:
                    edge_penalty = PREFERENCE_PENALTY_M
                label = (distance + edge.distance, new_transfers, penalty + edge_penalty)
                nstate = (nxt, edge.line)
                if nstate in settled:
                    continue
                cost = self._cost(label)
                old = self._costs.get(nstate)
                if old is None or cost < old:
                    self._costs[nstate] = cost
                    self._labels[nstate] = label
                    self._edge_to[nstate] = (state, edge)
                    pq.push(cost, nstate)

        for state, cost in self._costs.items():
            node = state[0]
            current = self._best_state.get(node)
            if current is None or cost < self._costs[current]:
                self._best_state[node] = state

        for node, state in self._best_state.items():
            distance, transfers, _ = self._labels[state]
            self.dist_to[node] = distance
            self.transfers_to[node] = transfers

    def has_path(self, target):
        """Return True if ``target`` is reachable under the current constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the station sequence and edge sequence from source to target.

        Returns:
            tuple: (list of station numbers from source to target,
                    list of Edge objects traversed between them)

        Raises:
            PathNotFoundError: If the target is unreachable.
        """
        if target not in self._best_state:
            raise PathNotFoundError(f"no path to station {target!r}")
        state = self._best_state[target]
        nodes = [target]
        edges = []
        while state in self._edge_to:
            prev_state, edge = self._edge_to[state]
            edges.append(edge)
            nodes.append(prev_state[0])
            state = prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the best path to ``target``."""
        if target not in self.transfers_to:
            raise PathNotFoundError(f"no path to station {target!r}")
        return self.transfers_to[target]
