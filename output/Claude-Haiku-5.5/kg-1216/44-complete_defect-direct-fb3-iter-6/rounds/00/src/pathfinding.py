"""
Shortest path computation for the Beijing Subway network.

Dijkstra's algorithm runs over search states (station, line, transfers).
Using the line of the arriving edge in the state makes transfer counting
exact at multi-line interchange stations. The transfer dimension is part of the
state only when a maximum transfer limit is configured, which keeps the state
space small otherwise.

Supported modes:
    shortest_distance : minimise total distance (meters).
    least_transfer    : minimise number of transfers, then distance.
    comprehensive     : distance plus a penalty per transfer.

Line preference adds a penalty to edges that are not on a preferred line.
"""

import itertools

from models import normalize_line_name
from priority_queue import MinPQ

MODES = ("shortest_distance", "least_transfer", "comprehensive")
DEFAULT_MODE = "shortest_distance"

# Penalty (in meters equivalent) for each transfer in comprehensive mode.
TRANSFER_PENALTY_METERS = 1000.0
# Large weight per transfer so that transfers dominate in least_transfer mode.
LEAST_TRANSFER_WEIGHT = 1.0e9
# Penalty (in meters equivalent) for travelling on a non-preferred line.
PREFERENCE_PENALTY_METERS = 300.0


class PathfindingConfig:
    """
    Configuration of a path query.

    Attributes:
        mode: One of MODES.
        max_transfers: Maximum allowed transfers, or None for unlimited.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode=DEFAULT_MODE, max_transfers=None, preferred_lines=None):
        if mode not in MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        if preferred_lines is None:
            preferred_lines = []
        elif isinstance(preferred_lines, str):
            preferred_lines = [preferred_lines]
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines)

    def is_preferred(self, line):
        """Return True if ``line`` matches one of the preferred lines."""
        key = normalize_line_name(line)
        return any(normalize_line_name(p) == key for p in self.preferred_lines)


class ShortestPath:
    """
    Single-source shortest path computation using Dijkstra's algorithm.

    Attributes:
        dist_to: dict mapping station number -> real travelled distance (meters)
                 of the chosen path from the source.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self._preferred_keys = {normalize_line_name(p) for p in self.config.preferred_lines}

        # Per-state bookkeeping. A state is (station, normalized line, transfers).
        self._cost = {}
        self._dist = {}
        self._trans = {}
        self._prev = {}
        self._edge = {}
        self._best_state = {}
        self.dist_to = {}

        self._run()

    def _step_cost(self, edge, transfer_step):
        """Compute the optimisation cost of traversing ``edge``."""
        cost = float(edge.weight)
        mode = self.config.mode
        if mode == "least_transfer":
            cost += transfer_step * LEAST_TRANSFER_WEIGHT
        elif mode == "comprehensive":
            cost += transfer_step * TRANSFER_PENALTY_METERS
        if self._preferred_keys and normalize_line_name(edge.line) not in self._preferred_keys:
            cost += PREFERENCE_PENALTY_METERS
        return cost

    def _run(self):
        """Execute Dijkstra's algorithm over the state graph."""
        limit = self.config.max_transfers
        start = (self.source, None, 0)
        self._cost[start] = 0.0
        self._dist[start] = 0.0
        self._trans[start] = 0
        self._prev[start] = None
        self._edge[start] = None

        done = set()
        seq = itertools.count()
        pq = MinPQ()
        pq.insert((0.0, next(seq)), start)

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in done:
                continue
            done.add(state)
            node, line, _ = state
            real_transfers = self._trans[state]
            base_cost = self._cost[state]
            base_dist = self._dist[state]

            for edge in self.graph.adj(node):
                nxt = edge.other(node)
                new_line = normalize_line_name(edge.line)
                step_t = 1 if (line is not None and new_line != line) else 0
                new_trans = real_transfers + step_t
                if limit is not None and new_trans > limit:
                    continue
                new_state = (nxt, new_line, new_trans if limit is not None else 0)
                if new_state in done:
                    continue
                new_cost = base_cost + self._step_cost(edge, step_t)
                if new_state not in self._cost or new_cost < self._cost[new_state]:
                    self._cost[new_state] = new_cost
                    self._dist[new_state] = base_dist + edge.weight
                    self._trans[new_state] = new_trans
                    self._prev[new_state] = state
                    self._edge[new_state] = edge
                    pq.insert((new_cost, next(seq)), new_state)

        # Select the best state for every station.
        best = {}
        for state, cost in self._cost.items():
            node = state[0]
            if node not in best or cost < self._cost[best[node]]:
                best[node] = state
        self._best_state = best
        self.dist_to = {node: self._dist[state] for node, state in best.items()}

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the configuration."""
        return target in self._best_state

    def path_with_edges(self, target):
        """
        Return the station sequence and edge sequence from source to target.

        Returns:
            tuple: (list of station numbers, list of Edge objects)

        Raises:
            ValueError: If the target is unreachable under the configuration.
        """
        if target not in self._best_state:
            raise ValueError(f"No path from station {self.source} to station {target}")
        state = self._best_state[target]
        states = []
        edges = []
        while state is not None:
            states.append(state)
            edge = self._edge[state]
            if edge is not None:
                edges.append(edge)
            state = self._prev[state]
        states.reverse()
        edges.reverse()
        stations = [s[0] for s in states]
        return stations, edges

    def get_transfer_count(self, target):
        """
        Return the number of line changes on the path to ``target``.

        Raises:
            ValueError: If the target is unreachable under the configuration.
        """
        if target not in self._best_state:
            raise ValueError(f"No path from station {self.source} to station {target}")
        return self._trans[self._best_state[target]]
