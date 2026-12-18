"""Shortest path computation with Dijkstra's algorithm.

Search runs over states ``(station_number, line)`` so that line changes
(transfers) can be counted exactly. Three query modes are supported:

* ``shortest_distance``: minimize total distance.
* ``least_transfer``: minimize transfers, then distance.
* ``comprehensive``: minimize distance plus a fixed penalty per transfer.

Optional line preference adds a penalty to edges on non-preferred lines, and
``max_transfers`` prunes paths that exceed the transfer limit.
"""

import math

from min_pq import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance cost of one transfer in comprehensive mode (meters).
TRANSFER_PENALTY_METERS = 3000.0
# Extra cost of riding a non-preferred line when a preference is set (meters).
NON_PREFERRED_LINE_PENALTY_METERS = 500.0


def _normalize_line(line):
    """Normalize a line name for case-insensitive comparison."""
    return " ".join(str(line).split()).casefold()


class PathfindingConfig:
    """Configuration for path queries.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{mode}'; expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        if preferred_lines is None:
            preferred_lines = []
        elif isinstance(preferred_lines, str):
            preferred_lines = [preferred_lines]
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = [str(l).strip() for l in preferred_lines if str(l).strip()]


class ShortestPath:
    """Dijkstra-based path finder from a single source station.

    Attributes:
        source: Source station number.
        config: The ``PathfindingConfig`` in use.
        dist_to: Mapping of station number to the real distance (meters) of
            the best path reaching it.
        cost_to: Mapping of station number to the optimized cost tuple.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_node(source):
            raise ValueError(f"source station {source!r} is not in the graph")
        self._graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self._preferred = {_normalize_line(l) for l in self.config.preferred_lines}
        self.dist_to = {}
        self.cost_to = {}
        self._transfers_to = {}
        self._best_state = {}
        self._state_cost = {}
        self._state_info = {}
        self._edge_to = {}
        self._run()

    # ----- search ----------------------------------------------------------

    def _cost(self, info):
        """Convert an aggregate ``(distance, transfers, weighted)`` into a cost tuple."""
        _, transfers, weighted = info
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, weighted)
        if mode == MODE_COMPREHENSIVE:
            return (weighted + transfers * TRANSFER_PENALTY_METERS,)
        return (weighted,)

    def _is_non_preferred(self, line):
        """Return True if a preference is set and ``line`` is not preferred."""
        return bool(self._preferred) and _normalize_line(line) not in self._preferred

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line) states."""
        start = (self.source, None)
        start_info = (0.0, 0, 0.0)
        start_cost = self._cost(start_info)
        self._state_cost[start] = start_cost
        self._state_info[start] = start_info

        pq = MinPQ()
        pq.insert(start_cost, start)
        finalized = set()
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in finalized:
                continue
            finalized.add(state)
            node, line = state
            dist, transfers, weighted = self._state_info[state]

            for edge in self._graph.adjacent(node):
                transfer = 1 if (line is not None and line != edge.line) else 0
                new_transfers = transfers + transfer
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                penalty = NON_PREFERRED_LINE_PENALTY_METERS if self._is_non_preferred(edge.line) else 0.0
                new_info = (dist + edge.weight, new_transfers, weighted + edge.weight + penalty)
                new_state = (edge.dest, edge.line)
                new_cost = self._cost(new_info)
                old_cost = self._state_cost.get(new_state)
                if old_cost is None or new_cost < old_cost:
                    self._state_cost[new_state] = new_cost
                    self._state_info[new_state] = new_info
                    self._edge_to[new_state] = (state, edge)
                    pq.insert(new_cost, new_state)

        # Pick the best state for each station.
        for state, cost in self._state_cost.items():
            node = state[0]
            current = self.cost_to.get(node)
            if current is None or cost < current:
                self.cost_to[node] = cost
                self._best_state[node] = state
                info = self._state_info[state]
                self.dist_to[node] = info[0]
                self._transfers_to[node] = info[1]

    # ----- queries ---------------------------------------------------------

    def has_path_to(self, target):
        """Return True if ``target`` is reachable from the source."""
        return target in self._best_state

    def get_distance(self, target):
        """Return the real distance (meters) to ``target`` or infinity if unreachable."""
        return self.dist_to.get(target, math.inf)

    def get_transfer_count(self, target):
        """Return the number of line changes on the best path to ``target`` (0 if unreachable)."""
        return self._transfers_to.get(target, 0)

    def path_with_edges(self, target):
        """Return the station sequence and the edges of the best path to ``target``.

        Returns:
            tuple: ``(stations, edges)`` where ``stations`` is a list of station
            numbers from source to target and ``edges`` is the list of traversed
            ``Edge`` objects. Both are empty if the target is unreachable.
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []
        nodes = []
        edges = []
        current = state
        while True:
            nodes.append(current[0])
            if current not in self._edge_to:
                break
            previous, edge = self._edge_to[current]
            edges.append(edge)
            current = previous
        nodes.reverse()
        edges.reverse()
        return nodes, edges
