"""Shortest path computation with Dijkstra's algorithm over a subway graph."""

import math

from minpq import MinPQ

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")

# Cost added per transfer in least_transfer mode (dominates distances).
LEAST_TRANSFER_PENALTY = 1e9
# Cost (in meters) added per transfer in comprehensive mode.
TRANSFER_PENALTY_METERS = 2000.0
# Extra cost ratio applied to edges on non-preferred lines.
PREFERENCE_PENALTY_RATIO = 0.2


class PathNotFoundError(Exception):
    """Raised when no path satisfies the query constraints."""


class PathfindingConfig:
    """Query configuration.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []
        self.validate()

    def validate(self):
        """Raise ValueError if any setting is invalid."""
        if self.mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{self.mode}', expected one of {VALID_MODES}")
        if self.max_transfers is not None:
            if (not isinstance(self.max_transfers, int) or isinstance(self.max_transfers, bool)
                    or self.max_transfers < 0):
                raise ValueError("max_transfers must be a non-negative integer")
        if not isinstance(self.preferred_lines, list):
            raise ValueError("preferred_lines must be a list of line names")


class ShortestPath:
    """Dijkstra-based shortest path search from a single source station.

    The search runs over states (station, line-of-last-edge). This makes
    transfer counting exact: a transfer happens when consecutive edges
    belong to different lines at the same station.

    Attributes:
        dist_to: dict mapping station number -> physical distance (meters)
            of the best path found under the chosen mode.
    """

    def __init__(self, graph, source, config=None):
        self._graph = graph
        self._source = source
        self._config = config if config is not None else PathfindingConfig()
        self._config.validate()

        self.dist_to = {}
        self._cost = {}        # state -> cost under the chosen mode
        self._meters = {}      # state -> physical distance in meters
        self._transfers = {}   # state -> number of transfers so far
        self._edge_to = {}     # state -> (previous state, edge)
        self._best = {}        # station number -> best state

        if not graph.has_vertex(source):
            raise ValueError(f"source station {source} is not in the graph")
        self._run()

    def _step_cost(self, edge, is_transfer):
        """Return the cost of traversing an edge under the configured mode."""
        cfg = self._config
        cost = float(edge.weight)
        if is_transfer:
            if cfg.mode == "least_transfer":
                cost += LEAST_TRANSFER_PENALTY
            elif cfg.mode == "comprehensive":
                cost += TRANSFER_PENALTY_METERS
        if cfg.preferred_lines and edge.line not in cfg.preferred_lines:
            cost += edge.weight * PREFERENCE_PENALTY_RATIO
        return cost

    def _run(self):
        """Execute Dijkstra's algorithm with a binary-heap priority queue."""
        start = (self._source, None)
        self._cost[start] = 0.0
        self._meters[start] = 0.0
        self._transfers[start] = 0

        pq = MinPQ()
        pq.insert(0.0, start)
        max_transfers = self._config.max_transfers

        while not pq.is_empty():
            cost, state = pq.del_min()
            if cost > self._cost.get(state, math.inf):
                continue  # stale queue entry
            station, line = state
            base_transfers = self._transfers[state]
            base_meters = self._meters[state]

            for edge in self._graph.adj(station):
                nxt = edge.other(station)
                is_transfer = line is not None and line != edge.line
                transfers = base_transfers + (1 if is_transfer else 0)
                if max_transfers is not None and transfers > max_transfers:
                    continue

                new_state = (nxt, edge.line)
                new_cost = cost + self._step_cost(edge, is_transfer)
                if new_cost < self._cost.get(new_state, math.inf):
                    self._cost[new_state] = new_cost
                    self._meters[new_state] = base_meters + edge.weight
                    self._transfers[new_state] = transfers
                    self._edge_to[new_state] = (state, edge)
                    pq.insert(new_cost, new_state)

        # Pick the cheapest state for every reachable station.
        for state, cost in self._cost.items():
            station = state[0]
            if station not in self._best or cost < self._cost[self._best[station]]:
                self._best[station] = state
        for station, state in self._best.items():
            self.dist_to[station] = self._meters[state]

    def has_path_to(self, target):
        """Return True if the target station is reachable under the constraints."""
        return target in self._best

    def path_with_edges(self, target):
        """Reconstruct the path from the source to the target.

        Returns:
            (list[int], list[Edge]): Station numbers from source to target,
            and the edges traversed between them.

        Raises:
            PathNotFoundError: If the target is unreachable.
        """
        if target not in self._best:
            raise PathNotFoundError(f"no path found to station {target}")
        start = (self._source, None)
        state = self._best[target]
        stations = [state[0]]
        edges = []
        while state != start:
            prev_state, edge = self._edge_to[state]
            edges.append(edge)
            stations.append(prev_state[0])
            state = prev_state
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line transfers on the path to the target.

        Raises:
            PathNotFoundError: If the target is unreachable.
        """
        if target not in self._best:
            raise PathNotFoundError(f"no path found to station {target}")
        return self._transfers[self._best[target]]
