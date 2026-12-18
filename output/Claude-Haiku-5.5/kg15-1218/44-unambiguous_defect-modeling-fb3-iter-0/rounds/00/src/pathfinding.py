"""
Path calculation: priority queue, pathfinding configuration and Dijkstra.

The search runs Dijkstra's algorithm over states (station, arrival line,
transfers so far). Transfers are penalized according to the query mode, and
optional line preferences add a soft penalty to non-preferred segments.
Reported distances are always the true physical distances in meters.
"""

import heapq
import itertools

from models import Edge

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Cost (in meter-equivalents) added for every line change.
TRANSFER_PENALTY_BY_MODE = {
    MODE_SHORTEST_DISTANCE: 0.0,
    MODE_LEAST_TRANSFER: 1_000_000.0,
    MODE_COMPREHENSIVE: 1500.0,
}

# Cost (meter-equivalents) added for each segment not on a preferred line.
PREFERENCE_PENALTY_METERS = 1000.0


class NoRouteError(Exception):
    """Raised when no path satisfies the constraints between two stations."""


class MinPQ:
    """
    Min priority queue implemented on top of a binary heap.

    Ties on the key are broken by insertion order, so items are never compared.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert ``item`` with priority ``key``."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return a ``(key, item)`` pair with the smallest key."""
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
        """Return True if the queue holds no items."""
        return not self._heap

    def __len__(self):
        return len(self._heap)


def _normalize_line(name):
    """Normalize a line name for case- and whitespace-insensitive comparison."""
    return " ".join(str(name).split()).casefold()


class PathfindingConfig:
    """
    Settings that control how paths are searched.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed line changes, or None for unlimited.
        preferred_lines: Line names that are favoured (may be empty).
    """

    def __init__(self, mode=MODE_COMPREHENSIVE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode '{mode}'; choose from {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = [str(line).strip() for line in (preferred_lines or []) if str(line).strip()]

    @property
    def transfer_penalty(self):
        """Cost added for each transfer, depending on the mode."""
        return TRANSFER_PENALTY_BY_MODE[self.mode]

    def is_preferred(self, line):
        """Return True if ``line`` is one of the preferred lines."""
        target = _normalize_line(line)
        return any(_normalize_line(pref) == target for pref in self.preferred_lines)

    def __repr__(self):
        return (f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
                f"preferred_lines={self.preferred_lines!r})")


class ShortestPath:
    """
    Dijkstra-based path computation from one source station.

    Attributes:
        dist_to: dict mapping station number -> physical distance in meters of
            the best path found to that station (only reachable stations).
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_node(source):
            raise ValueError(f"Source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig(mode=MODE_SHORTEST_DISTANCE)
        self.dist_to = {}
        self._cost = {}      # state -> search cost (distance + penalties)
        self._meters = {}    # state -> physical distance in meters
        self._prev = {}      # state -> (previous state, edge) or None
        self._best_state = {}  # station number -> best state reaching it
        self._run()

    def _run(self):
        """Execute Dijkstra's algorithm with a priority queue (O((V+E) log V))."""
        cfg = self.config
        track_transfers = cfg.max_transfers is not None
        penalty = cfg.transfer_penalty
        use_preference = bool(cfg.preferred_lines)

        # State: (station number, line used to arrive, transfers so far).
        start = (self.source, None, 0)
        self._cost[start] = 0.0
        self._meters[start] = 0.0
        self._prev[start] = None

        pq = MinPQ()
        pq.insert(0.0, start)
        settled = set()

        while not pq.is_empty():
            cost, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            node, line_in, transfers = state

            for edge in self.graph.neighbors(node):
                nxt = edge.other(node)
                is_transfer = line_in is not None and edge.line != line_in
                new_transfers = transfers + (1 if is_transfer else 0)
                if track_transfers and new_transfers > cfg.max_transfers:
                    continue

                step = edge.weight
                if is_transfer:
                    step += penalty
                if use_preference and not cfg.is_preferred(edge.line):
                    step += PREFERENCE_PENALTY_METERS

                next_state = (nxt, edge.line, new_transfers if track_transfers else 0)
                if next_state in settled:
                    continue
                new_cost = cost + step
                if next_state not in self._cost or new_cost < self._cost[next_state]:
                    self._cost[next_state] = new_cost
                    self._meters[next_state] = self._meters[state] + edge.weight
                    self._prev[next_state] = (state, edge)
                    pq.insert(new_cost, next_state)

        # Pick the cheapest state for every reachable station.
        best_cost = {}
        for state, cost in self._cost.items():
            node = state[0]
            if node not in best_cost or cost < best_cost[node]:
                best_cost[node] = cost
                self._best_state[node] = state
        for node, state in self._best_state.items():
            self.dist_to[node] = self._meters[state]

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the current configuration."""
        return target in self._best_state

    def path_with_edges(self, target):
        """
        Reconstruct the path from the source to ``target``.

        Returns:
            tuple: (list of station numbers from source to target,
                    list of Edge objects traversed between them)

        Raises:
            NoRouteError: If the target is unreachable.
        """
        if target not in self._best_state:
            raise NoRouteError(f"No path from station {self.source} to station {target}")
        state = self._best_state[target]
        nodes = []
        edges = []
        while True:
            nodes.append(state[0])
            previous = self._prev[state]
            if previous is None:
                break
            prev_state, edge = previous
            edges.append(edge)
            state = prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to ``target``."""
        _, edges = self.path_with_edges(target)
        return sum(1 for i in range(1, len(edges)) if edges[i].line != edges[i - 1].line)
