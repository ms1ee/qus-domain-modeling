"""Shortest-path computation on the subway network using Dijkstra's algorithm.

Search states are triples ``(station, current_line, transfers_so_far)`` so that
line changes (transfers) can be counted, limited and penalized. The priority
queue is a binary heap (``MinPQ``), giving O((V+E) log V) behaviour for the
state graph.
"""

import itertools
import math

from min_pq import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Cost added per transfer in comprehensive mode, expressed in meters.
TRANSFER_PENALTY_COMPREHENSIVE = 1000.0
# Dominating cost per transfer in least_transfer mode (distance breaks ties).
LEAST_TRANSFER_WEIGHT = 1.0e9
# Cost added for every edge that is not on a preferred line, in meters.
PREFERENCE_PENALTY = 500.0


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum number of transfers allowed, or None for no limit.
        preferred_lines: Lines the passenger prefers; other lines are penalized.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []

    def validate(self):
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{self.mode}', expected one of {', '.join(VALID_MODES)}")
        if self.max_transfers is not None:
            if isinstance(self.max_transfers, bool) or not isinstance(self.max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if self.max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")

    def transfer_cost(self):
        """Return the extra search cost incurred by one transfer in this mode."""
        if self.mode == MODE_LEAST_TRANSFER:
            return LEAST_TRANSFER_WEIGHT
        if self.mode == MODE_COMPREHENSIVE:
            return TRANSFER_PENALTY_COMPREHENSIVE
        return 0.0


class ShortestPath:
    """Single-source optimal paths computed with Dijkstra's algorithm.

    Attributes:
        dist_to: Mapping from station number to the actual travelled distance
            (meters) of the computed path to that station.
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.config.validate()
        self.dist_to = {}
        self._cost_to = {}
        self._transfers_to = {}
        self._best_state = {}
        self._parent = {}
        self._run()

    def _run(self):
        graph = self.graph
        all_lines = set()
        for vertex in graph.vertices():
            for edge in graph.adjacent(vertex):
                all_lines.add(edge.line)

        # Upper bound on transfers keeps the state space finite.
        cap = self.config.max_transfers
        if cap is None:
            cap = len(all_lines)
        transfer_cost = self.config.transfer_cost()
        preferred = set(self.config.preferred_lines)

        start = (self.source, None, 0)
        cost_of = {start: 0.0}
        dist_of = {start: 0}
        self._parent = {start: None}

        queue = MinPQ()
        seq = itertools.count()
        queue.insert((0.0, next(seq)), start)

        while not queue.is_empty():
            (cost, _), state = queue.del_min()
            if cost > cost_of.get(state, math.inf):
                continue  # stale queue entry
            node, line, transfers = state

            if node not in self._best_state:
                # First time a station is popped it has its optimal state.
                self._best_state[node] = state
                self.dist_to[node] = dist_of[state]
                self._transfers_to[node] = transfers
                self._cost_to[node] = cost

            for edge in graph.adjacent(node):
                new_transfers = transfers
                step = edge.weight
                if line is not None and edge.line != line:
                    new_transfers += 1
                    if new_transfers > cap:
                        continue
                    step += transfer_cost
                if preferred and edge.line not in preferred:
                    step += PREFERENCE_PENALTY

                new_cost = cost + step
                new_state = (edge.dest, edge.line, new_transfers)
                if new_cost < cost_of.get(new_state, math.inf):
                    cost_of[new_state] = new_cost
                    dist_of[new_state] = dist_of[state] + edge.weight
                    self._parent[new_state] = (state, edge)
                    queue.insert((new_cost, next(seq)), new_state)

    def has_path_to(self, target):
        """Return True if ``target`` is reachable from the source."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the station sequence and edge sequence from source to target.

        Returns:
            tuple: ``(stations, edges)`` where ``stations`` is a list of station
            numbers starting at the source and ending at the target, and
            ``edges`` is the list of ``Edge`` objects traversed between them.
            If the target is unreachable, both lists are empty.
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []

        stations = []
        edges = []
        while True:
            stations.append(state[0])
            parent = self._parent.get(state)
            if parent is None:
                break
            prev_state, edge = parent
            edges.append(edge)
            state = prev_state
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to ``target``.

        Returns 0 for the source and for unreachable targets.
        """
        return self._transfers_to.get(target, 0)

    def get_cost(self, target):
        """Return the search cost (distance plus penalties) of the path to target."""
        return self._cost_to.get(target, math.inf)
