"""Shortest path computation using Dijkstra's algorithm with a binary heap.

The search runs over states ``(station, last_line, transfers)`` so that line
changes and transfer counts can be tracked exactly. This makes it possible to
enforce a maximum transfer limit, to penalise transfers in the comprehensive
and least-transfer modes, and to honour line preferences.
"""
import heapq
import itertools
import math

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Extra cost (in meters-equivalent) added for every line change in comprehensive mode.
TRANSFER_PENALTY_M = 500.0
# Dominant cost per transfer in least_transfer mode (distance only breaks ties).
LEAST_TRANSFER_WEIGHT = 1e9
# Extra cost for travelling on a line that is not preferred (non-shortest modes).
LINE_PREFERENCE_PENALTY_M = 300.0


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed line changes, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []

    def validate(self):
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{self.mode}', expected one of {', '.join(VALID_MODES)}")
        if self.max_transfers is not None:
            if not isinstance(self.max_transfers, int) or isinstance(self.max_transfers, bool):
                raise ValueError("max_transfers must be an integer")
            if self.max_transfers < 0:
                raise ValueError("max_transfers must not be negative")


class MinPQ:
    """Binary-heap min priority queue.

    Items with equal priority are served in insertion order. Insertion and
    removal both run in O(log n).
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, item, priority):
        """Insert an item with the given priority."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self):
        """Remove and return the item with the smallest priority.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        return heapq.heappop(self._heap)[2]

    def min_priority(self):
        """Return the smallest priority without removing the item."""
        if not self._heap:
            raise IndexError("min_priority from an empty priority queue")
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    def __len__(self):
        return len(self._heap)


class ShortestPath:
    """Single-source shortest path search over a subway Graph.

    Attributes:
        dist_to: Dict mapping every station number in the graph to the physical
            distance (meters) of the chosen path from the source. Unreachable
            stations map to math.inf.
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.config.validate()

        self.dist_to = {}
        self._cost = {}          # state -> accumulated search cost
        self._meters = {}        # state -> accumulated physical distance
        self._edge_to = {}       # state -> (previous state, edge)
        self._best_state = {}    # station number -> best state reaching it
        self._run()

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------
    def _edge_cost(self, edge, transferred):
        """Return the search cost contributed by traversing ``edge``."""
        mode = self.config.mode
        cost = edge.weight
        if transferred:
            if mode == MODE_LEAST_TRANSFER:
                cost += LEAST_TRANSFER_WEIGHT
            elif mode == MODE_COMPREHENSIVE:
                cost += TRANSFER_PENALTY_M
        if mode != MODE_SHORTEST_DISTANCE and self.config.preferred_lines:
            if edge.line not in self.config.preferred_lines:
                cost += LINE_PREFERENCE_PENALTY_M
        return cost

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line, transfers) states."""
        max_transfers = self.config.max_transfers
        start = (self.source, None, 0)
        self._cost[start] = 0.0
        self._meters[start] = 0

        pq = MinPQ()
        pq.insert(start, 0.0)
        settled = set()

        while not pq.is_empty():
            state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            node, last_line, transfers = state

            for edge in self.graph.adj(node):
                nxt_node = edge.other(node)
                transferred = last_line is not None and edge.line != last_line
                nxt_transfers = transfers + (1 if transferred else 0)
                if max_transfers is not None and nxt_transfers > max_transfers:
                    continue

                nxt_state = (nxt_node, edge.line, nxt_transfers)
                if nxt_state in settled:
                    continue
                new_cost = self._cost[state] + self._edge_cost(edge, transferred)
                if new_cost < self._cost.get(nxt_state, math.inf):
                    self._cost[nxt_state] = new_cost
                    self._meters[nxt_state] = self._meters[state] + edge.weight
                    self._edge_to[nxt_state] = (state, edge)
                    pq.insert(nxt_state, new_cost)

        # Pick the cheapest state for every reachable station.
        for state, cost in self._cost.items():
            node = state[0]
            best = self._best_state.get(node)
            if best is None or cost < self._cost[best]:
                self._best_state[node] = state
                self.dist_to[node] = self._meters[state]

        # Every vertex gets an entry; unreachable ones are infinite.
        for vertex in self.graph.vertices():
            self.dist_to.setdefault(vertex, math.inf)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def has_path_to(self, target):
        """Return True if ``target`` is reachable from the source."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the station sequence and edge sequence from source to target.

        Returns:
            tuple: (list of station numbers, list of Edge objects). Both are
            empty if the target is unreachable. For source == target the
            station list contains only the source and the edge list is empty.
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []
        nodes = [state[0]]
        edges = []
        while state in self._edge_to:
            prev_state, edge = self._edge_to[state]
            edges.append(edge)
            nodes.append(prev_state[0])
            state = prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to target (0 if unreachable)."""
        state = self._best_state.get(target)
        if state is None:
            return 0
        return state[2]
