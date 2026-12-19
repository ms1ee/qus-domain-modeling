"""Shortest-path computation over the subway network.

The search runs Dijkstra's algorithm on a *state graph*. A state is the tuple
``(station_number, arrival_line, transfers_so_far)``. Tracking the line that
was used to arrive at a station is what allows transfers (line changes at
multi-line interchange stations) to be counted and limited, and allows the
``comprehensive`` and ``least_transfer`` modes to penalise them.

Priority queue operations use ``MinPQ`` (binary heap), giving the
O((V + E) log V) complexity required by the PRD. Transfer counts are bounded
by ``HARD_TRANSFER_CAP``, so the state space is finite.
"""

import math

from minpq import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Default maximum number of line changes allowed on a route.
DEFAULT_MAX_TRANSFERS = 10
# Upper bound used when no transfer limit is configured (keeps search finite).
HARD_TRANSFER_CAP = 20
# Cost added per transfer in least_transfer mode; far larger than any route
# distance so that the number of transfers dominates the comparison.
TRANSFER_COST_LEAST = 10 ** 9
# Equivalent distance penalty (meters) per transfer in comprehensive mode.
TRANSFER_PENALTY_COMPREHENSIVE = 1500
# Penalty (meters) applied to each edge whose line is not preferred.
NON_PREFERRED_LINE_PENALTY = 500


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum allowed number of transfers, or None for the
            hard cap ``HARD_TRANSFER_CAP``.
        preferred_lines: List of preferred line names (soft preference).
    """

    def __init__(self, mode=MODE_COMPREHENSIVE, max_transfers=DEFAULT_MAX_TRANSFERS,
                 preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown path mode '{mode}'; expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = [str(line).strip() for line in (preferred_lines or [])
                                if str(line).strip()]

    @property
    def transfer_limit(self):
        """The effective transfer limit used by the search."""
        if self.max_transfers is None:
            return HARD_TRANSFER_CAP
        return min(self.max_transfers, HARD_TRANSFER_CAP)


class ShortestPath:
    """Dijkstra-based single-source shortest path computation.

    Attributes:
        dist_to: Mapping station number -> minimal path cost to reach it.
            In ``shortest_distance`` mode this equals the distance in meters.
            In other modes it is the weighted cost used by the mode (see
            ``distance_meters`` for the physical distance).
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_node(source):
            raise ValueError(f"Source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self._best_state = {}   # station number -> finalised state
        self._state_cost = {}   # state -> best known cost
        self._state_prev = {}   # state -> (previous state, Edge used)
        self._preferred = {line.casefold() for line in self.config.preferred_lines}
        self._transfer_limit = self.config.transfer_limit
        self._run()

    # ------------------------------------------------------------------
    # Cost model
    # ------------------------------------------------------------------
    def _edge_cost(self, edge, is_transfer):
        """Return the cost of traversing ``edge`` under the configured mode."""
        cost = edge.distance
        if self._preferred and edge.line.casefold() not in self._preferred:
            cost += NON_PREFERRED_LINE_PENALTY
        if is_transfer:
            mode = self.config.mode
            if mode == MODE_LEAST_TRANSFER:
                cost += TRANSFER_COST_LEAST
            elif mode == MODE_COMPREHENSIVE:
                cost += TRANSFER_PENALTY_COMPREHENSIVE
        return cost

    # ------------------------------------------------------------------
    # Dijkstra main loop
    # ------------------------------------------------------------------
    def _run(self):
        start_state = (self.source, None, 0)
        self._state_cost[start_state] = 0
        pq = MinPQ()
        pq.insert(0, start_state)

        while not pq.is_empty():
            cost, state = pq.del_min()
            if cost > self._state_cost.get(state, math.inf):
                continue  # stale queue entry
            node, line, transfers = state

            # The first time a station is popped its cost is final.
            if node not in self.dist_to:
                self.dist_to[node] = cost
                self._best_state[node] = state

            for edge in self.graph.adj(node):
                is_transfer = line is not None and edge.line != line
                new_transfers = transfers + (1 if is_transfer else 0)
                if new_transfers > self._transfer_limit:
                    continue
                next_node = edge.other(node)
                next_state = (next_node, edge.line, new_transfers)
                new_cost = cost + self._edge_cost(edge, is_transfer)
                if new_cost < self._state_cost.get(next_state, math.inf):
                    self._state_cost[next_state] = new_cost
                    self._state_prev[next_state] = (state, edge)
                    pq.insert(new_cost, next_state)

    # ------------------------------------------------------------------
    # Public query API
    # ------------------------------------------------------------------
    def has_path_to(self, target):
        """Return True if ``target`` is reachable within the transfer limit."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the station sequence and edges of the optimal path.

        Returns:
            tuple: ``(nodes, edges)`` where ``nodes`` is the list of station
            numbers from source to target and ``edges`` the list of Edge
            objects between consecutive stations. Both are empty if the target
            is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        nodes = []
        edges = []
        while True:
            nodes.append(state[0])
            prev = self._state_prev.get(state)
            if prev is None:
                break
            prev_state, edge = prev
            edges.append(edge)
            state = prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the optimal path to ``target``.

        Returns 0 if the target is unreachable.
        """
        if target not in self._best_state:
            return 0
        return self._best_state[target][2]

    def distance_meters(self, target):
        """Return the physical length in meters of the optimal path to ``target``."""
        _, edges = self.path_with_edges(target)
        return sum(edge.distance for edge in edges)
