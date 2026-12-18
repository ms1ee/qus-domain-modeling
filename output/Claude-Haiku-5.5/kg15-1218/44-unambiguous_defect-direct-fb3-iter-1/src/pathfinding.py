"""Path calculation for the subway network.

Contains a heap-based priority queue (``MinPQ``), the query configuration
(``PathfindingConfig``) and the Dijkstra-based ``ShortestPath`` search.

The search runs over states ``(station, current_line)`` so that line changes
(transfers) can be counted and limited. Costs are expressed in "equivalent
meters": the physical distance of every ride plus a mode-dependent penalty for
every transfer and an optional penalty for riding non-preferred lines.
"""

import heapq
import itertools


# Penalty (in equivalent meters) added per transfer for each query mode.
_MODE_TRANSFER_COST = {
    "shortest_distance": 0.0,
    "least_transfer": 1e7,   # larger than any realistic network distance
    "comprehensive": 800.0,  # a transfer is worth roughly 800 m of riding
}

# Penalty (equivalent meters) per ride on a line that is not preferred.
NON_PREFERRED_PENALTY = 500.0


class MinPQ:
    """Min priority queue implemented with a binary heap (``heapq``).

    Insertion and removal are O(log n). Ties on the key are broken by
    insertion order so that items are never compared directly.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert ``item`` with priority ``key``."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return ``(key, item)`` with the smallest key."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue has no items."""
        return not self._heap

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """Options that control how a route is calculated.

    Attributes:
        mode: ``shortest_distance``, ``least_transfer`` or ``comprehensive``.
        max_transfers: maximum allowed number of transfers, or None for no limit.
        preferred_lines: list of line names that are preferred; riding other
            lines incurs a soft penalty. Empty list means no preference.
    """

    VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])
        self.validate()

    def validate(self):
        """Raise ValueError if any option holds an invalid value."""
        if self.mode not in self.VALID_MODES:
            raise ValueError(
                f"unknown mode '{self.mode}', expected one of: {', '.join(self.VALID_MODES)}"
            )
        if self.max_transfers is not None:
            if isinstance(self.max_transfers, bool) or not isinstance(self.max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if self.max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")

    @property
    def transfer_cost(self):
        """Penalty added for every transfer under the current mode."""
        return _MODE_TRANSFER_COST[self.mode]


class ShortestPath:
    """Dijkstra shortest-path search from one source station.

    After construction the following are available:
        dist_to: dict mapping station number -> actual riding distance (m)
            of the chosen path to that station.
        get_transfer_count(target): number of transfers on that path.
        path_with_edges(target): the station sequence and oriented edges.

    Stations that cannot be reached (for example because the transfer limit
    excludes every route) are absent from ``dist_to``.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"unknown source station number: {source!r}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._transfers_to = {}
        self._best_state = {}   # station number -> best (station, line) state
        self._state_info = {}   # state -> (cost, distance, transfers)
        self._prev = {}         # state -> (previous state, Edge)
        self._run()

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line) states."""
        cfg = self.config
        transfer_cost = cfg.transfer_cost
        max_transfers = cfg.max_transfers
        preferred = set(cfg.preferred_lines)

        start = (self.source, None)
        self._state_info[start] = (0.0, 0, 0)
        pq = MinPQ()
        pq.insert(0.0, start)
        settled = set()

        while not pq.is_empty():
            cost, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            station, line = state
            _, distance, transfers = self._state_info[state]

            for edge in self.graph.adjacent(station):
                # Changing line at a station is a transfer; the first ride
                # from the source does not count as one.
                step_transfer = 1 if (line is not None and edge.line != line) else 0
                new_transfers = transfers + step_transfer
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                step_cost = float(edge.distance)
                if step_transfer:
                    step_cost += transfer_cost
                if preferred and edge.line not in preferred:
                    step_cost += NON_PREFERRED_PENALTY

                new_cost = cost + step_cost
                next_state = (edge.dest, edge.line)
                old = self._state_info.get(next_state)
                if old is not None and old[0] <= new_cost:
                    continue
                self._state_info[next_state] = (
                    new_cost,
                    distance + edge.distance,
                    new_transfers,
                )
                self._prev[next_state] = (state, edge)
                pq.insert(new_cost, next_state)

        # Pick the cheapest state for every station reached.
        for state, (cost, _, _) in self._state_info.items():
            station = state[0]
            current = self._best_state.get(station)
            if current is None or cost < self._state_info[current][0]:
                self._best_state[station] = state

        for station, state in self._best_state.items():
            _, distance, transfers = self._state_info[state]
            self.dist_to[station] = distance
            self._transfers_to[station] = transfers

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the current constraints."""
        return target in self._best_state

    def get_transfer_count(self, target):
        """Return the number of transfers on the path to ``target``.

        Returns 0 if the target is unreachable (check ``has_path_to`` first).
        """
        return self._transfers_to.get(target, 0)

    def path_with_edges(self, target):
        """Reconstruct the path from the source to ``target``.

        Returns:
            (stations, edges): ``stations`` is the ordered list of station
            numbers from source to target; ``edges`` is the ordered list of
            oriented Edge objects. Both are empty lists if unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        edges = []
        while state in self._prev:
            previous_state, edge = self._prev[state]
            edges.append(edge)
            state = previous_state
        edges.reverse()
        stations = [self.source] + [edge.dest for edge in edges]
        return stations, edges
