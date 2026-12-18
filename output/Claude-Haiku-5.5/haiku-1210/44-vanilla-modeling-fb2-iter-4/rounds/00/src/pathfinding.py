"""Shortest path computation using Dijkstra's algorithm with a binary-heap priority queue.

The search runs over states ``(station_number, line_of_arrival)`` so that
transfers between lines can be counted and constrained. Supported modes:

* ``shortest_distance``: minimise total travel distance (meters).
* ``least_transfer``: minimise the number of transfers, then distance.
* ``comprehensive``: minimise distance + TRANSFER_PENALTY_METERS * transfers.

Line preferences add a penalty to every ride on a non-preferred line, and
``max_transfers`` prunes any path exceeding the transfer limit.
"""

import itertools

from errors import NoPathError

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Composite-score weight of one transfer, expressed in meters of equivalent distance.
TRANSFER_PENALTY_METERS = 1000.0
# Penalty added for each ride on a line outside the passenger's preference list.
LINE_PREFERENCE_PENALTY_METERS = 2000.0


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: Lines the passenger prefers (list of line names).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class MinPQ:
    """Binary min-heap priority queue.

    Entries are stored as ``(key, sequence, value)`` so that ties are broken by
    insertion order and values never need to be comparable.
    """

    def __init__(self):
        self.heap_array = []
        self._sequence = itertools.count()

    @property
    def size(self):
        """Number of entries currently in the queue."""
        return len(self.heap_array)

    def is_empty(self):
        """Return True if the queue has no entries."""
        return not self.heap_array

    def insert(self, key, value):
        """Insert ``value`` with priority ``key``."""
        self.heap_array.append((key, next(self._sequence), value))
        self._swim(len(self.heap_array) - 1)

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self.heap_array:
            raise IndexError("Priority queue is empty")
        return self.heap_array[0][0]

    def del_min(self):
        """Remove and return ``(key, value)`` with the smallest key."""
        if not self.heap_array:
            raise IndexError("Priority queue is empty")
        top = self.heap_array[0]
        last = self.heap_array.pop()
        if self.heap_array:
            self.heap_array[0] = last
            self._sink(0)
        return top[0], top[2]

    def _less(self, i, j):
        a = self.heap_array[i]
        b = self.heap_array[j]
        return (a[0], a[1]) < (b[0], b[1])

    def _swap(self, i, j):
        self.heap_array[i], self.heap_array[j] = self.heap_array[j], self.heap_array[i]

    def _swim(self, k):
        while k > 0:
            parent = (k - 1) // 2
            if self._less(k, parent):
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sink(self, k):
        n = len(self.heap_array)
        while True:
            left = 2 * k + 1
            right = left + 1
            smallest = k
            if left < n and self._less(left, smallest):
                smallest = left
            if right < n and self._less(right, smallest):
                smallest = right
            if smallest == k:
                break
            self._swap(k, smallest)
            k = smallest


class ShortestPath:
    """Dijkstra-based path finder from a single source station.

    Attributes:
        dist_to: dict mapping station number -> real distance (meters) of the
            best path found to that station.
        source: Source station number.
        config: The PathfindingConfig in use.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_node(source):
            raise ValueError(f"Unknown source station number {source}")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self._transfers_to = {}
        self._start = (source, None)
        self._parent = {}
        self._best = {}
        self._run()

    def _priority(self, distance, transfers, penalty):
        """Compute the comparable search priority for a labelled state."""
        total = distance + penalty
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, total)
        if mode == MODE_COMPREHENSIVE:
            return total + transfers * TRANSFER_PENALTY_METERS
        return total

    def _run(self):
        """Execute Dijkstra's algorithm over the (station, line) state space."""
        config = self.config
        preferred = set(config.preferred_lines)

        # label = (priority, distance, transfers, preference_penalty)
        labels = {self._start: (self._priority(0.0, 0, 0.0), 0.0, 0, 0.0)}
        queue = MinPQ()
        queue.insert(labels[self._start][0], self._start)
        finalized = set()

        while not queue.is_empty():
            _, state = queue.del_min()
            if state in finalized:
                continue
            finalized.add(state)
            station, line = state
            _, dist, transfers, penalty = labels[state]

            for edge in self.graph.adj(station):
                nxt = edge.other(station)
                new_transfers = transfers
                if line is not None and edge.line != line:
                    new_transfers += 1
                if config.max_transfers is not None and new_transfers > config.max_transfers:
                    continue
                new_dist = dist + edge.distance
                new_penalty = penalty
                if preferred and edge.line not in preferred:
                    new_penalty += LINE_PREFERENCE_PENALTY_METERS
                next_state = (nxt, edge.line)
                if next_state in finalized:
                    continue
                priority = self._priority(new_dist, new_transfers, new_penalty)
                old = labels.get(next_state)
                if old is None or priority < old[0]:
                    labels[next_state] = (priority, new_dist, new_transfers, new_penalty)
                    self._parent[next_state] = (state, edge)
                    queue.insert(priority, next_state)

        # Pick the best state for every reachable station.
        for state, label in labels.items():
            station = state[0]
            current = self._best.get(station)
            if current is None or label[0] < labels[current][0]:
                self._best[station] = state
        for station, state in self._best.items():
            _, dist, transfers, _ = labels[state]
            self.dist_to[station] = dist
            self._transfers_to[station] = transfers

    def has_path(self, target):
        """Return True if ``target`` is reachable from the source."""
        return target in self._best

    def path_with_edges(self, target):
        """Return ``(station_numbers, edges)`` for the best path to ``target``.

        ``station_numbers`` runs from the source to the target inclusive;
        ``edges`` contains the traversed edges in the same order.

        Raises:
            NoPathError: If the target cannot be reached under the configuration.
        """
        if target not in self._best:
            raise NoPathError(f"No path reachable to station number {target}")
        state = self._best[target]
        stations = [target]
        edges = []
        while state != self._start:
            prev_state, edge = self._parent[state]
            edges.append(edge)
            stations.append(prev_state[0])
            state = prev_state
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line transfers on the best path to ``target``."""
        if target not in self._transfers_to:
            raise NoPathError(f"No path reachable to station number {target}")
        return self._transfers_to[target]
