"""
Path calculation for the subway network.

Implements Dijkstra's algorithm over a state graph whose states are
``(station_number, line_of_last_edge)``. This lets the algorithm count line
changes (transfers) exactly while still computing shortest paths.

Query modes:
    shortest_distance: minimise the total distance in meters.
    least_transfer:    minimise transfers first, distance second.
    comprehensive:     minimise distance plus a transfer penalty
                       (a composite score balancing distance and transfers).

Line preference: edges operated by a non-preferred line receive an extra penalty,
so preferred lines are chosen whenever the detour is reasonable.
"""

import heapq
import itertools
import math

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")

# Penalty (in meter-equivalents) added for each transfer.
TRANSFER_PENALTY_COMPREHENSIVE = 2000.0
# Very large penalty so that transfers dominate distance in least_transfer mode.
TRANSFER_PENALTY_LEAST_TRANSFER = 1_000_000_000.0
# Penalty (in meter-equivalents) for an edge not operated by a preferred line.
PREFERENCE_PENALTY = 1000.0


class PathfindingConfig:
    """
    Configuration of a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode="comprehensive", max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []

    def validate(self) -> None:
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in VALID_MODES:
            raise ValueError(f"Unknown query mode '{self.mode}'; expected one of {', '.join(VALID_MODES)}")
        if self.max_transfers is not None:
            if not isinstance(self.max_transfers, int) or isinstance(self.max_transfers, bool):
                raise ValueError("max_transfers must be an integer")
            if self.max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        if not all(isinstance(line, str) for line in self.preferred_lines):
            raise ValueError("preferred_lines must be a list of strings")

    def transfer_penalty(self) -> float:
        """Return the penalty added per transfer for the configured mode."""
        if self.mode == "least_transfer":
            return TRANSFER_PENALTY_LEAST_TRANSFER
        if self.mode == "comprehensive":
            return TRANSFER_PENALTY_COMPREHENSIVE
        return 0.0


class MinPQ:
    """
    Min priority queue implemented on top of a binary heap.

    Items with equal priority are returned in insertion order.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, priority, item) -> None:
        """Insert an item with the given priority."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self):
        """Remove and return ``(priority, item)`` with the smallest priority."""
        priority, _, item = heapq.heappop(self._heap)
        return priority, item

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._heap

    def __len__(self) -> int:
        return len(self._heap)


class ShortestPath:
    """
    Dijkstra-based path finder from one source station.

    Attributes:
        dist_to: Mapping station number -> best weighted cost from the source.
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.config.validate()

        self.dist_to = {}
        self._best_state = {}      # station -> state with the lowest cost
        self._state_cost = {}      # state -> cost
        self._state_transfers = {} # state -> transfers used so far
        self._prev = {}            # state -> (previous state, edge used)
        self._preferred = {line.casefold() for line in self.config.preferred_lines}
        self._transfer_penalty = self.config.transfer_penalty()

        self._run()

    def _edge_cost(self, edge, is_transfer) -> float:
        """Weighted cost of traversing an edge, including penalties."""
        cost = edge.distance
        if is_transfer:
            cost += self._transfer_penalty
        if self._preferred and edge.line.casefold() not in self._preferred:
            cost += PREFERENCE_PENALTY
        return cost

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over the (station, line) state graph."""
        start = (self.source, None)
        self._state_cost[start] = 0.0
        self._state_transfers[start] = 0
        self.dist_to[self.source] = 0.0
        self._best_state[self.source] = start

        queue = MinPQ()
        queue.insert(0.0, start)
        max_transfers = self.config.max_transfers

        while not queue.is_empty():
            cost, state = queue.del_min()
            if cost > self._state_cost[state]:
                continue  # stale queue entry

            node, current_line = state
            transfers = self._state_transfers[state]

            for edge in self.graph.adjacency(node):
                is_transfer = current_line is not None and current_line != edge.line
                new_transfers = transfers + (1 if is_transfer else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                new_cost = cost + self._edge_cost(edge, is_transfer)
                next_state = (edge.dest, edge.line)
                if new_cost < self._state_cost.get(next_state, math.inf):
                    self._state_cost[next_state] = new_cost
                    self._state_transfers[next_state] = new_transfers
                    self._prev[next_state] = (state, edge)
                    queue.insert(new_cost, next_state)
                    if new_cost < self.dist_to.get(edge.dest, math.inf):
                        self.dist_to[edge.dest] = new_cost
                        self._best_state[edge.dest] = next_state

    def has_path(self, target) -> bool:
        """Return True if the target station is reachable from the source."""
        return target in self._best_state

    def path_with_edges(self, target) -> tuple:
        """
        Reconstruct the path from the source to the target.

        Returns:
            (list of station numbers from source to target, list of Edge objects).
            Both lists are empty if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []

        state = self._best_state[target]
        nodes = [state[0]]
        edges = []
        while state in self._prev:
            previous_state, edge = self._prev[state]
            edges.append(edge)
            nodes.append(previous_state[0])
            state = previous_state

        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target) -> int:
        """Return the number of line changes on the path to the target."""
        _, edges = self.path_with_edges(target)
        return sum(1 for previous, following in zip(edges, edges[1:]) if previous.line != following.line)

    def get_total_distance(self, target) -> float:
        """Return the total distance in meters on the path to the target."""
        _, edges = self.path_with_edges(target)
        return sum(edge.distance for edge in edges)
