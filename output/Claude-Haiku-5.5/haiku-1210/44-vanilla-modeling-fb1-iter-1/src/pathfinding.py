"""Shortest path computation (Dijkstra with a binary-heap priority queue).

The search runs over states (station, line of arrival, transfers so far) so
that transfer counts, transfer limits and line preferences can be honoured
exactly.
"""

import heapq
import itertools

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Lexicographic weight of one transfer in least-transfer mode (meters).
# Larger than any realistic total network distance, so transfers dominate.
TRANSFER_LEXICO_WEIGHT = 10 ** 9
# Composite-score penalty per transfer in comprehensive mode (meters).
COMPREHENSIVE_TRANSFER_PENALTY_M = 2000.0
# Soft penalty per edge that is not on a preferred line (meters).
PREFERRED_LINE_PENALTY_M = 500.0
# Transfer cap used when no maximum is configured.
DEFAULT_TRANSFER_CAP = 10


class MinPQ:
    """Min priority queue implemented on top of a binary heap.

    Items with equal keys are returned in insertion order.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert an item with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return ``(key, item)`` with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self):
        """Return the smallest key without removing it."""
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue has no items."""
        return not self._heap

    def size(self):
        """Return the number of queued items."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed transfers, or None for no explicit limit.
        preferred_lines: List of preferred line names (soft preference).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode '{mode}'. Valid modes: {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class ShortestPath:
    """Dijkstra-based shortest path computation from one source station.

    Attributes:
        dist_to: dict mapping station number to the best cost found
            (meters in shortest-distance mode; mode-specific cost otherwise).
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_node(source):
            raise ValueError(f"Unknown source station number: {source}")
        self._graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._state_cost = {}
        self._state_transfers = {}
        self._edge_to = {}
        self._best_state = {}
        self._run()

    # ------------------------------------------------------------------
    # Core search
    # ------------------------------------------------------------------
    def _transfer_cap(self):
        """Maximum transfers allowed during the search."""
        if self.config.max_transfers is not None:
            return self.config.max_transfers
        return DEFAULT_TRANSFER_CAP

    def _step_cost(self, edge, transfer_added):
        """Cost of traversing ``edge`` under the configured mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            inc = transfer_added * TRANSFER_LEXICO_WEIGHT + edge.weight
        elif mode == MODE_COMPREHENSIVE:
            inc = edge.weight + transfer_added * COMPREHENSIVE_TRANSFER_PENALTY_M
        else:
            inc = edge.weight
        if self.config.preferred_lines and edge.line not in self.config.preferred_lines:
            inc += PREFERRED_LINE_PENALTY_M
        return inc

    def _run(self):
        """Execute Dijkstra's algorithm over the (station, line, transfers) states."""
        cap = self._transfer_cap()
        start = (self.source, "", 0)
        self._state_cost[start] = 0.0
        self._state_transfers[start] = 0

        pq = MinPQ()
        pq.insert(0.0, start)
        settled = set()

        while not pq.is_empty():
            cost, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            node, line, transfers = state

            for edge in self._graph.neighbors(node):
                nxt = edge.other(node)
                added = 1 if (line and edge.line != line) else 0
                new_transfers = transfers + added
                if new_transfers > cap:
                    continue
                new_state = (nxt, edge.line, new_transfers)
                if new_state in settled:
                    continue
                new_cost = cost + self._step_cost(edge, added)
                old_cost = self._state_cost.get(new_state)
                if old_cost is None or new_cost < old_cost:
                    self._state_cost[new_state] = new_cost
                    self._state_transfers[new_state] = new_transfers
                    self._edge_to[new_state] = (state, edge)
                    pq.insert(new_cost, new_state)

        # Pick the best state for every station.
        for state, cost in self._state_cost.items():
            node = state[0]
            if node not in self._best_state or cost < self.dist_to[node]:
                self._best_state[node] = state
                self.dist_to[node] = cost

    # ------------------------------------------------------------------
    # Public queries
    # ------------------------------------------------------------------
    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the configuration."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the station sequence and edges of the best path to ``target``.

        Returns:
            tuple: (list of station numbers from source to target, list of Edge
            objects in travel order). Both lists are empty if unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        nodes = []
        edges = []
        while True:
            nodes.append(state[0])
            if state not in self._edge_to:
                break  # reached the source state
            prev_state, edge = self._edge_to[state]
            edges.append(edge)
            state = prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes along the best path to ``target``."""
        if target not in self._best_state:
            return 0
        _, edges = self.path_with_edges(target)
        count = 0
        for prev, cur in zip(edges, edges[1:]):
            if prev.line != cur.line:
                count += 1
        return count
