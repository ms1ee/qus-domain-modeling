"""Shortest-path computation for the subway network.

Implements Dijkstra's algorithm with a binary-heap priority queue (``MinPQ``).
The search runs over states ``(station, arrival line, transfers so far)`` so
that line changes (transfers) can be counted, limited, and penalised. The
reported distance of every path is the true physical distance in meters.

Modes:
    shortest_distance: minimise total travelled distance.
    least_transfer:    minimise number of transfers, then distance.
    comprehensive:     distance + transfer penalty + line-preference penalty.
"""

import heapq

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)
DEFAULT_MODE = MODE_SHORTEST_DISTANCE

# Extra priority cost (in meters-equivalent) added for every transfer.
TRANSFER_COST = {
    MODE_SHORTEST_DISTANCE: 0.0,
    MODE_LEAST_TRANSFER: 1e9,
    MODE_COMPREHENSIVE: 1500.0,
}

# Extra priority cost for riding a line that is not in the preference list.
# Applied only in comprehensive mode.
PREFERENCE_PENALTY = 300.0


class NoPathError(Exception):
    """Raised when no path exists under the current constraints."""


class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed transfers, or None for unlimited.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode=DEFAULT_MODE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(
                f"unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}"
            )
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class MinPQ:
    """Min-priority queue backed by a binary heap (``heapq``).

    Items are ``(priority, key)`` tuples. Lazy deletion is used by the
    Dijkstra implementation, so duplicate keys may be present.

    Attributes:
        heap: The underlying list of (priority, key) tuples.
        size: Number of items currently in the queue.
    """

    def __init__(self):
        self.heap = []
        self.size = 0

    def insert(self, priority, key):
        """Insert an item in O(log n)."""
        heapq.heappush(self.heap, (priority, key))
        self.size += 1

    def del_min(self):
        """Remove and return the (priority, key) pair with the smallest priority."""
        if self.size == 0:
            raise IndexError("del_min from empty priority queue")
        item = heapq.heappop(self.heap)
        self.size -= 1
        return item

    def min_item(self):
        """Return the smallest (priority, key) pair without removing it."""
        if self.size == 0:
            raise IndexError("min_item from empty priority queue")
        return self.heap[0]

    def is_empty(self):
        """Return True if the queue holds no items."""
        return self.size == 0

    def __len__(self):
        return self.size


class _State:
    """Search state record used by ShortestPath."""

    __slots__ = (
        "priority",
        "node",
        "line",
        "transfers",
        "distance",
        "prev_key",
        "edge",
    )

    def __init__(self, priority, node, line, transfers, distance, prev_key, edge):
        self.priority = priority
        self.node = node
        self.line = line
        self.transfers = transfers
        self.distance = distance
        self.prev_key = prev_key
        self.edge = edge


class ShortestPath:
    """Single-source shortest paths over the subway graph.

    Attributes:
        dist_to: dict station number -> real travelled distance (meters) of
            the best path found to that station.
        edge_to: dict station number -> Edge used to arrive at that station on
            the best path (the source has no entry).
    """

    def __init__(self, graph, source, config=None):
        if source not in graph.adjacency:
            raise ValueError(f"unknown source station number '{source}'")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.max_transfers = self.config.max_transfers
        self.preferred_lines = list(self.config.preferred_lines)
        self.dist_to = {}
        self.edge_to = {}
        self._states = {}
        self._best_key = {}
        self._transfer_cap = self._compute_transfer_cap()
        self._run()

    @staticmethod
    def _state_key(node, line, transfers):
        return f"{node}|{line}|{transfers}"

    def _compute_transfer_cap(self):
        """Bound on transfers tracked during search (keeps the state space finite)."""
        if self.max_transfers is not None:
            return self.max_transfers
        return len(self.graph.all_lines()) + 2

    def _run(self):
        """Execute Dijkstra's algorithm over the transfer-aware state space."""
        mode = self.config.mode
        transfer_cost = TRANSFER_COST[mode]
        preferred = set(self.preferred_lines)
        use_preference = mode == MODE_COMPREHENSIVE and bool(preferred)

        start_key = self._state_key(self.source, "", 0)
        self._states[start_key] = _State(0.0, self.source, "", 0, 0.0, None, None)

        pq = MinPQ()
        pq.insert(0.0, start_key)
        settled = set()

        while not pq.is_empty():
            priority, key = pq.del_min()
            if key in settled:
                continue
            state = self._states[key]
            if priority > state.priority:
                continue  # stale queue entry
            settled.add(key)

            for edge in self.graph.neighbors(state.node):
                transfers = state.transfers
                step = float(edge.distance)

                if state.line and edge.line != state.line:
                    if transfers + 1 > self._transfer_cap:
                        continue
                    transfers += 1
                    step += transfer_cost

                if use_preference and edge.line not in preferred:
                    step += PREFERENCE_PENALTY

                new_priority = priority + step
                new_key = self._state_key(edge.dest, edge.line, transfers)
                existing = self._states.get(new_key)
                if existing is None or new_priority < existing.priority:
                    self._states[new_key] = _State(
                        new_priority,
                        edge.dest,
                        edge.line,
                        transfers,
                        state.distance + edge.distance,
                        key,
                        edge,
                    )
                    pq.insert(new_priority, new_key)

        # Pick the best state for every station.
        for key, state in self._states.items():
            best = self._best_key.get(state.node)
            if best is None or state.priority < self._states[best].priority:
                self._best_key[state.node] = key

        for node, key in self._best_key.items():
            state = self._states[key]
            self.dist_to[node] = state.distance
            if state.edge is not None:
                self.edge_to[node] = state.edge

    def has_path(self, target):
        """Return True if the target station number is reachable."""
        return target in self._best_key

    def distance_to(self, target):
        """Return the travelled distance (meters) to target.

        Raises:
            NoPathError: If target is unreachable.
        """
        if target not in self._best_key:
            raise NoPathError(f"no path from {self.source} to {target}")
        return self.dist_to[target]

    def path_with_edges(self, target):
        """Return the station numbers and edges of the best path to target.

        Returns:
            tuple: (list of station numbers from source to target,
                    list of Edge objects along the path).

        Raises:
            NoPathError: If target is unreachable under the current constraints.
        """
        key = self._best_key.get(target)
        if key is None:
            raise NoPathError(f"no path from {self.source} to {target}")

        nodes = []
        edges = []
        current = key
        while current is not None:
            state = self._states[current]
            nodes.append(state.node)
            if state.edge is not None:
                edges.append(state.edge)
            current = state.prev_key
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the best path to target.

        Raises:
            NoPathError: If target is unreachable.
        """
        key = self._best_key.get(target)
        if key is None:
            raise NoPathError(f"no path from {self.source} to {target}")
        return self._states[key].transfers
