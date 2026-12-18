"""Shortest path computation on the subway graph using Dijkstra's algorithm.

The search runs over states ``(station_number, line_of_arrival)`` so that
transfer counts are exact: changing lines at a station is a state change and
is counted as one transfer. A binary-heap priority queue (``MinPQ``) gives the
O((V + E) log V) behaviour required by the PRD.
"""

import heapq
import itertools

# Extra cost (in meters) charged per transfer in the "comprehensive" mode.
TRANSFER_PENALTY_METERS = 1000.0

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")


class PathNotFoundError(Exception):
    """Raised when no path exists between two stations under the given constraints."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of 'shortest_distance', 'least_transfer', 'comprehensive'.
        max_transfers: maximum number of allowed transfers, or None for no limit.
        preferred_lines: list of preferred line names; used as a tie-breaker that
            favours routes travelling on these lines.
    """

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class MinPQ:
    """Binary min-heap priority queue.

    Items with equal priority are returned in insertion order, which keeps the
    behaviour deterministic and avoids comparing the items themselves.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, priority, item):
        """Insert an item with a priority (smaller priority is served first)."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self):
        """Remove and return the (priority, item) pair with the smallest priority.

        Raises:
            IndexError: if the queue is empty.
        """
        if not self._heap:
            raise IndexError("MinPQ is empty")
        priority, _, item = heapq.heappop(self._heap)
        return priority, item

    def min_priority(self):
        """Return the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("MinPQ is empty")
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    @property
    def size(self):
        """Number of items currently in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)


class ShortestPath:
    """Dijkstra's shortest path computation from one source station.

    The cost of a state is the lexicographic tuple ``(primary, distance, non_preferred)``
    where ``primary`` depends on the mode:

    * shortest_distance: total distance in meters.
    * least_transfer: number of transfers (distance breaks ties).
    * comprehensive: distance plus ``TRANSFER_PENALTY_METERS`` per transfer.

    Attributes:
        dist_to: dict mapping station number -> total distance (meters) of the best path.
        transfers_to: dict mapping station number -> number of transfers of the best path.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_number(source):
            raise KeyError(f"Unknown source station number {source}")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self.transfers_to = {}
        self._best_state = {}
        self._parent = {}
        self._run()

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line) states."""
        mode = self.config.mode
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        start = (self.source, None)
        # label = (cost tuple, distance, non_preferred_count, transfers)
        labels = {start: ((0.0, 0.0, 0), 0.0, 0, 0)}
        done = set()
        pq = MinPQ()
        pq.insert(labels[start][0], start)

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in done:
                continue
            done.add(state)

            cost, distance, non_preferred, transfers = labels[state]
            station, prev_line = state

            for edge in self.graph.neighbors(station):
                nxt = edge.other(station)
                transfer_inc = 1 if (prev_line is not None and edge.line != prev_line) else 0
                new_transfers = transfers + transfer_inc
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                new_state = (nxt, edge.line)
                if new_state in done:
                    continue

                new_distance = distance + edge.distance
                new_non_preferred = non_preferred + (1 if preferred and edge.line not in preferred else 0)

                if mode == "shortest_distance":
                    primary_inc = edge.distance
                elif mode == "least_transfer":
                    primary_inc = float(transfer_inc)
                else:  # comprehensive
                    primary_inc = edge.distance + TRANSFER_PENALTY_METERS * transfer_inc

                new_cost = (cost[0] + primary_inc, new_distance, new_non_preferred)
                if new_state not in labels or new_cost < labels[new_state][0]:
                    labels[new_state] = (new_cost, new_distance, new_non_preferred, new_transfers)
                    self._parent[new_state] = (state, edge)
                    pq.insert(new_cost, new_state)

        # Select the best label per station across all arrival lines.
        for state, label in labels.items():
            node = state[0]
            current = self._best_state.get(node)
            if current is None or label[0] < labels[current][0]:
                self._best_state[node] = state

        for node, state in self._best_state.items():
            self.dist_to[node] = labels[state][1]
            self.transfers_to[node] = labels[state][3]

    def has_path(self, target):
        """Return True if the target station is reachable under the configuration."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the complete path from the source to ``target``.

        Returns:
            tuple: (list of station numbers from source to target,
                    list of Edge objects traversed in the same order).

        Raises:
            PathNotFoundError: if the target is unreachable.
        """
        if target not in self._best_state:
            raise PathNotFoundError(f"No path found to station number {target}")
        state = self._best_state[target]
        nodes = [target]
        edges = []
        while state in self._parent:
            previous, edge = self._parent[state]
            edges.append(edge)
            nodes.append(previous[0])
            state = previous
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line transfers on the best path to ``target``.

        Raises:
            PathNotFoundError: if the target is unreachable.
        """
        if target not in self.transfers_to:
            raise PathNotFoundError(f"No path found to station number {target}")
        return self.transfers_to[target]
