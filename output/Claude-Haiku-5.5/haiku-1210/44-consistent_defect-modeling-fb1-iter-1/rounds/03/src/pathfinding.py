"""
Shortest path computation for the subway network.

Dijkstra's algorithm is run over *states* ``(station_number, arriving_line)``
so that line changes (transfers) can be counted and constrained. The priority
of each state is a cost tuple determined by the query mode:

* ``shortest_distance``: minimise total distance (meters).
* ``least_transfer``: minimise the number of transfers, then distance.
* ``comprehensive``: minimise a composite score of distance plus a penalty
  for every transfer.

Line preferences add a penalty for every edge that does not belong to a
preferred line. ``max_transfers`` prunes any path exceeding the limit.
"""

import math

try:
    from .min_pq import MinPQ
except ImportError:  # imported as a top-level module (src/ on sys.path)
    from min_pq import MinPQ

# Equivalent distance cost (meters) of one transfer in comprehensive mode.
TRANSFER_PENALTY_METERS = 1000.0
# Penalty (meters) for riding on a line that is not preferred by the user.
NON_PREFERRED_LINE_PENALTY_METERS = 500.0

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []

    def cost_key(self, distance, transfers, preference_penalty):
        """Build the comparable cost tuple for a partial path.

        Args:
            distance: Accumulated distance in meters.
            transfers: Accumulated number of transfers.
            preference_penalty: Accumulated line-preference penalty in meters.

        Returns:
            tuple: Cost key; smaller tuples are better.
        """
        effective = distance + preference_penalty
        if self.mode == "least_transfer":
            return (transfers, effective)
        if self.mode == "comprehensive":
            score = effective + TRANSFER_PENALTY_METERS * transfers
            return (score, effective)
        return (effective,)


class ShortestPath:
    """Dijkstra-based optimal path computation from a single source station.

    Attributes:
        dist_to: Mapping station number -> total distance (meters) of the
            selected path from the source (``inf`` if unreachable).
        transfers_to: Mapping station number -> number of transfers on the
            selected path.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_node(source):
            raise ValueError(f"Unknown source station number: {source!r}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {node: math.inf for node in graph.nodes()}
        self.transfers_to = {}
        self._state_cost = {}   # state -> cost key
        self._state_info = {}   # state -> (distance, transfers, preference penalty)
        self._parent = {}       # state -> (previous state, edge)
        self._best_state = {}   # station number -> best state reaching it
        self._run()

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line) states."""
        cfg = self.config
        preferred = set(cfg.preferred_lines)

        start = (self.source, None)
        self._state_info[start] = (0.0, 0, 0.0)
        self._state_cost[start] = cfg.cost_key(0.0, 0, 0.0)

        pq = MinPQ()
        pq.insert(self._state_cost[start], start)
        settled = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)

            node, line = state
            distance, transfers, penalty = self._state_info[state]

            for edge in self.graph.adjacent(node):
                # A transfer happens when the arriving line differs from the new edge's line.
                new_transfers = transfers
                if line is not None and edge.line != line:
                    new_transfers += 1
                if cfg.max_transfers is not None and new_transfers > cfg.max_transfers:
                    continue

                new_penalty = penalty
                if preferred and edge.line not in preferred:
                    new_penalty += NON_PREFERRED_LINE_PENALTY_METERS

                new_distance = distance + edge.distance
                next_state = (edge.dest, edge.line)
                if next_state in settled:
                    continue

                next_cost = cfg.cost_key(new_distance, new_transfers, new_penalty)
                old_cost = self._state_cost.get(next_state)
                if old_cost is None or next_cost < old_cost:
                    self._state_cost[next_state] = next_cost
                    self._state_info[next_state] = (new_distance, new_transfers, new_penalty)
                    self._parent[next_state] = (state, edge)
                    pq.insert(next_cost, next_state)

        # Pick the best state for every reachable station.
        for state, cost in self._state_cost.items():
            node = state[0]
            current = self._best_state.get(node)
            if current is None or cost < self._state_cost[current]:
                self._best_state[node] = state

        for node, state in self._best_state.items():
            distance, transfers, _ = self._state_info[state]
            self.dist_to[node] = distance
            self.transfers_to[node] = transfers

    def has_path(self, target):
        """Return True if ``target`` is reachable from the source."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Reconstruct the optimal path by backtracking from ``target``.

        Returns:
            tuple: ``(stations, edges)`` where ``stations`` is the list of
            station numbers ordered from the target back to the source (the
            target is first, the source is last) and ``edges`` is the list of
            traversed edges in the same end-to-start order. Both lists are
            empty if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []

        state = self._best_state[target]
        nodes = [state[0]]
        edges = []
        while state in self._parent:
            previous, edge = self._parent[state]
            edges.append(edge)
            nodes.append(previous[0])
            state = previous
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of transfers on the optimal path to ``target``."""
        return self.transfers_to.get(target, 0)
