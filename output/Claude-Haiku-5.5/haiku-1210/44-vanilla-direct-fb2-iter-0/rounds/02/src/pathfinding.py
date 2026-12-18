"""Shortest path computation with Dijkstra's algorithm and a binary-heap priority queue.

The search runs over states ``(station_number, arrival_line)`` so that line
changes (transfers) can be counted and penalised. Three cost models are
supported:

* ``shortest_distance``: minimise total distance (tie-break: fewer transfers).
* ``least_transfer``: minimise number of transfers (tie-break: distance).
* ``comprehensive``: minimise distance + TRANSFER_PENALTY_METERS * transfers.

A preferred-line list adds LINE_PREFERENCE_PENALTY_METERS to edges outside the
preferred lines. Costs are tuples (primary, secondary) compared
lexicographically; all increments are non-negative so Dijkstra is valid.
"""

import heapq
import itertools

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Composite score parameters (in meters-equivalent).
TRANSFER_PENALTY_METERS = 1000.0
LINE_PREFERENCE_PENALTY_METERS = 500.0


class NoPathError(Exception):
    """Raised when no path satisfies the query constraints."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])

    def validate(self):
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{self.mode}'")
        if self.max_transfers is not None:
            if not isinstance(self.max_transfers, int) or self.max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        return self

    def copy(self):
        """Return an independent copy of this configuration."""
        return PathfindingConfig(self.mode, self.max_transfers, list(self.preferred_lines))


class MinPQ:
    """Binary-heap min priority queue.

    Items with equal priority are dequeued in insertion order, and items are
    never compared directly (a counter breaks ties).
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, priority, item):
        """Insert ``item`` with the given (comparable) priority."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self):
        """Remove and return the item with the smallest priority."""
        if not self._heap:
            raise IndexError("priority queue underflow")
        return heapq.heappop(self._heap)[2]

    def min_priority(self):
        """Return the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue has no items."""
        return not self._heap

    def size(self):
        """Return the number of items in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)


class ShortestPath:
    """Single-source shortest path computation over a subway ``Graph``.

    Attributes:
        source: Station number of the origin.
        dist_to: dict mapping station number -> physical distance in meters of
            the best path found (only for reachable stations).
    """

    def __init__(self, graph, source, config=None):
        self._graph = graph
        self.source = source
        self.config = (config if config is not None else PathfindingConfig()).validate()
        self.dist_to = {}
        self._cost = {}        # state -> (primary, secondary) cost
        self._info = {}        # state -> (transfer_count, physical distance)
        self._edge_to = {}     # state -> (previous_state, Edge)
        self._best_state = {}  # station number -> best state reaching it
        self._run()

    # ----- core algorithm --------------------------------------------------
    def _increment(self, moved, is_transfer):
        """Return the cost increment (primary, secondary) for one edge."""
        t_inc = 1 if is_transfer else 0
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (float(t_inc), moved)
        if mode == MODE_COMPREHENSIVE:
            return (moved + TRANSFER_PENALTY_METERS * t_inc, float(t_inc))
        return (moved, float(t_inc))

    def _run(self):
        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        start = (self.source, None)  # no arrival line at the origin
        self._cost[start] = (0.0, 0.0)
        self._info[start] = (0, 0.0)

        pq = MinPQ()
        # The queue item carries both the cost and the state so that
        # del_min() returns exactly what the loop unpacks.
        pq.insert(self._cost[start], (self._cost[start], start))
        settled = set()

        while not pq.is_empty():
            cost, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)

            station, line = state
            transfers, dist = self._info[state]
            for edge in self._graph.adj(station):
                is_transfer = line is not None and edge.line != line
                new_transfers = transfers + (1 if is_transfer else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                penalty = 0.0
                if preferred and edge.line not in preferred:
                    penalty = LINE_PREFERENCE_PENALTY_METERS
                moved = edge.weight + penalty

                inc = self._increment(moved, is_transfer)
                new_cost = (cost[0] + inc[0], cost[1] + inc[1])
                new_state = (edge.dest, edge.line)

                old_cost = self._cost.get(new_state)
                if old_cost is None or new_cost < old_cost:
                    self._cost[new_state] = new_cost
                    self._info[new_state] = (new_transfers, dist + edge.weight)
                    self._edge_to[new_state] = (state, edge)
                    pq.insert(new_cost, (new_cost, new_state))

        # Pick the best state for each station and expose physical distances.
        for state, cost in self._cost.items():
            station = state[0]
            best = self._best_state.get(station)
            if best is None or cost < self._cost[best]:
                self._best_state[station] = state
        for station, state in self._best_state.items():
            self.dist_to[station] = self._info[state][1]

    # ----- queries ---------------------------------------------------------
    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the query constraints."""
        return target in self._best_state

    def distance_to(self, target):
        """Return the physical distance (meters) of the path to ``target``.

        Raises:
            NoPathError: If the target is unreachable.
        """
        if target not in self.dist_to:
            raise NoPathError(f"no path to station number {target}")
        return self.dist_to[target]

    def path_with_edges(self, target):
        """Return the station sequence and edge sequence from source to target.

        Returns:
            tuple: ``(stations, edges)`` where ``stations`` is a list of station
            numbers starting at the source and ending at ``target``, and
            ``edges`` is the list of ``Edge`` objects between consecutive
            stations. For the source itself, ``([source], [])``. For an
            unreachable target, ``([], [])``.
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []

        edges = []
        while state in self._edge_to:
            prev_state, edge = self._edge_to[state]
            edges.append(edge)
            state = prev_state
        edges.reverse()

        if not edges:
            return [self.source], []
        stations = [edges[0].source] + [edge.dest for edge in edges]
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to ``target``.

        Returns 0 for unreachable targets (check ``has_path_to`` first).
        """
        state = self._best_state.get(target)
        if state is None:
            return 0
        return self._info[state][0]
