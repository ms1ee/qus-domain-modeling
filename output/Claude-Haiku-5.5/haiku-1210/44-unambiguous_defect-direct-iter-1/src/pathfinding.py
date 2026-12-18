"""Path calculation: priority queue, configuration and Dijkstra-based shortest paths.

The search runs Dijkstra's algorithm over states ``(station number, arriving line)``
so that transfers (line changes) can be counted and penalised exactly. All costs
are non-negative, so Dijkstra's algorithm remains correct. Complexity is
O((V+E) log V) for the usual single-line case; the state expansion only adds a
constant factor equal to the number of lines per station.
"""

import heapq
import itertools

from models import Graph  # noqa: F401  (used for type documentation)

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Penalty (in meter-equivalent cost units) added for each line change.
TRANSFER_PENALTY_COMPREHENSIVE_M = 1000
# Very large penalty so that transfers dominate distance in least-transfer mode.
TRANSFER_PENALTY_LEAST_TRANSFER_M = 10 ** 9
# Penalty added for riding a line not listed in the user's line preference.
NON_PREFERRED_LINE_PENALTY_M = 500


class MinPQ:
    """Min priority queue implemented on top of a binary heap (``heapq``).

    Items with equal priority are returned in insertion order; a monotonically
    increasing counter prevents comparisons between the (possibly
    non-comparable) items themselves.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, priority, item):
        """Insert ``item`` with the given priority."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self):
        """Remove and return ``(priority, item)`` with the smallest priority."""
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        priority, _, item = heapq.heappop(self._heap)
        return priority, item

    def min(self):
        """Return ``(priority, item)`` with the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("min from an empty priority queue")
        priority, _, item = self._heap[0]
        return priority, item

    def is_empty(self):
        return not self._heap

    def size(self):
        return len(self._heap)

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum allowed number of line changes, or ``None`` for no limit.
        preferred_lines: Lines the passenger prefers; riding other lines is penalised.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}'. Valid modes: {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = [str(line).strip() for line in (preferred_lines or []) if str(line).strip()]

    def __repr__(self):
        return (f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
                f"preferred_lines={self.preferred_lines!r})")


class ShortestPath:
    """Dijkstra-based shortest path computation from a single source station.

    Attributes:
        dist_to: ``dict[station number, distance in meters]`` for reachable stations.
    """

    def __init__(self, graph, source, config=None):
        if source not in graph.adj:
            raise ValueError(f"Source station {source} is not part of the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        # Per-state bookkeeping; a state is (station number, arriving line or None).
        self._state_cost = {}
        self._state_dist = {}
        self._state_transfers = {}
        self._state_parent = {}
        # Per-station: the finalised (cheapest) state reaching that station.
        self._best_state = {}
        self._run()

    def _transfer_penalty(self):
        if self.config.mode == MODE_LEAST_TRANSFER:
            return TRANSFER_PENALTY_LEAST_TRANSFER_M
        if self.config.mode == MODE_COMPREHENSIVE:
            return TRANSFER_PENALTY_COMPREHENSIVE_M
        return 0

    def _run(self):
        """Execute Dijkstra's algorithm over the (station, line) state space."""
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)
        transfer_penalty = self._transfer_penalty()

        pq = MinPQ()
        start = (self.source, None)
        self._state_cost[start] = 0
        self._state_dist[start] = 0
        self._state_transfers[start] = 0
        self._state_parent[start] = None
        pq.insert(0, start)

        finalized = set()
        while not pq.is_empty():
            cost, state = pq.del_min()
            if state in finalized:
                continue
            finalized.add(state)
            node, line = state

            # The first finalised state of a station is its cheapest one.
            if node not in self._best_state:
                self._best_state[node] = state
                self.dist_to[node] = self._state_dist[state]

            base_dist = self._state_dist[state]
            base_transfers = self._state_transfers[state]

            for edge in self.graph.adj.get(node, []):
                nxt = edge.other(node)
                new_state = (nxt, edge.line)
                if new_state in finalized:
                    continue

                transfers = base_transfers
                step = edge.weight
                if line is not None and edge.line != line:
                    transfers += 1
                    if max_transfers is not None and transfers > max_transfers:
                        continue
                    step += transfer_penalty

                if preferred and edge.line not in preferred:
                    step += NON_PREFERRED_LINE_PENALTY_M

                new_cost = cost + step
                old_cost = self._state_cost.get(new_state)
                if old_cost is None or new_cost < old_cost:
                    self._state_cost[new_state] = new_cost
                    self._state_dist[new_state] = base_dist + edge.weight
                    self._state_transfers[new_state] = transfers
                    self._state_parent[new_state] = (state, edge)
                    pq.insert(new_cost, new_state)

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the current configuration."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the path to ``target`` as ``(station numbers, edges)``.

        The station list starts at the source and ends at ``target``; the edge
        list has exactly one fewer element. Unreachable targets yield ``([], [])``.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        nodes = [state[0]]
        edges = []
        while True:
            parent = self._state_parent[state]
            if parent is None:
                break
            prev_state, edge = parent
            edges.append(edge)
            nodes.append(prev_state[0])
            state = prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to ``target`` (0 if unreachable)."""
        if target not in self._best_state:
            return 0
        return self._state_transfers[self._best_state[target]]

    def get_distance(self, target):
        """Return the physical distance in meters to ``target``, or None if unreachable."""
        return self.dist_to.get(target)
