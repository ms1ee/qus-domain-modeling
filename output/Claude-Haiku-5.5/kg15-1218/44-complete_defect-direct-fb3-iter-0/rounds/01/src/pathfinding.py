"""Shortest-path computation using Dijkstra's algorithm with a binary-heap priority queue.

The search runs over states (station, arriving_line) so that line changes
(transfers) can be counted exactly. This also handles multi-line interchange
stations correctly, because each line arriving at an interchange is a
separate state.
"""

import heapq
import itertools

MODES = ("shortest_distance", "least_transfer", "comprehensive")

# In "comprehensive" mode each transfer is worth this many meters of cost.
TRANSFER_PENALTY_METERS = 1000.0
# In "least_transfer" mode transfers dominate the cost so distance only breaks ties.
LEAST_TRANSFER_WEIGHT = 1e12
# Extra cost added for every edge that is not on a preferred line.
LINE_PREFERENCE_PENALTY_METERS = 2000.0


class MinPQ:
    """Min priority queue implemented on top of a binary heap.

    Items with equal keys are returned in insertion order, and items are
    never compared directly.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert an item with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return the (key, item) pair with the smallest key."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._heap

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of MODES: "shortest_distance", "least_transfer", "comprehensive".
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        if mode not in MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {MODES}")
        if max_transfers is not None:
            if not isinstance(max_transfers, int) or isinstance(max_transfers, bool):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers cannot be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])

    @staticmethod
    def _normalize_line(line) -> str:
        return " ".join(str(line).split()).casefold()

    def is_preferred(self, line) -> bool:
        """Return True if the given line is among the preferred lines."""
        normalized = self._normalize_line(line)
        return any(self._normalize_line(p) == normalized for p in self.preferred_lines)

    def __repr__(self):
        return (f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
                f"preferred_lines={self.preferred_lines!r})")


class ShortestPath:
    """Dijkstra-based optimal path search from a single source station.

    Attributes:
        dist_to: Mapping station number -> total distance in meters of the
            chosen path from the source (only reachable stations).
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_node(source):
            raise ValueError(f"Source node {source} does not exist in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self._transfers = {}
        self._best_state = {}   # station number -> best (node, line) state
        self._pred = {}         # state -> (previous_state, edge)
        self._run()

    def _transfer_weight(self) -> float:
        mode = self.config.mode
        if mode == "least_transfer":
            return LEAST_TRANSFER_WEIGHT
        if mode == "comprehensive":
            return TRANSFER_PENALTY_METERS
        return 0.0

    def _run(self):
        """Execute Dijkstra's algorithm over (station, arriving line) states."""
        max_transfers = self.config.max_transfers
        transfer_weight = self._transfer_weight()
        has_preference = bool(self.config.preferred_lines)

        start = (self.source, None)
        best_cost = {start: 0.0}
        label = {start: (0.0, 0)}  # state -> (distance in meters, transfers)
        done = set()
        pq = MinPQ()
        pq.insert(0.0, start)

        while not pq.is_empty():
            cost, state = pq.del_min()
            if state in done or cost > best_cost[state]:
                continue
            done.add(state)

            node, line = state
            dist, transfers = label[state]
            if node not in self._best_state:
                self._best_state[node] = state
                self.dist_to[node] = dist
                self._transfers[node] = transfers

            for edge in self.graph.adjacent(node):
                transfer_inc = 1 if (line is not None and edge.line != line) else 0
                new_transfers = transfers + transfer_inc
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                penalty = 0.0
                if has_preference and not self.config.is_preferred(edge.line):
                    penalty = LINE_PREFERENCE_PENALTY_METERS

                increment = edge.distance + penalty + transfer_inc * transfer_weight
                new_cost = cost + increment
                new_state = (edge.dest, edge.line)
                if new_state in done:
                    continue
                if new_state not in best_cost or new_cost < best_cost[new_state]:
                    best_cost[new_state] = new_cost
                    label[new_state] = (dist + edge.distance, new_transfers)
                    self._pred[new_state] = (state, edge)
                    pq.insert(new_cost, new_state)

    def has_path_to(self, target) -> bool:
        """Return True if the target station is reachable within the constraints."""
        return target in self._best_state

    def distance_to(self, target) -> float:
        """Return the path distance in meters, or infinity if unreachable."""
        return self.dist_to.get(target, float("inf"))

    def get_transfer_count(self, target) -> int:
        """Return the number of line changes on the path to target (0 if unreachable)."""
        return self._transfers.get(target, 0)

    def path_with_edges(self, target):
        """Reconstruct the path from the source to the target.

        Returns:
            A tuple (stations, edges) where stations is the list of station
            numbers from source to target and edges is the list of Edge objects
            traversed between consecutive stations. Both are empty if the
            target is unreachable.
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []
        nodes = []
        edges = []
        while True:
            nodes.append(state[0])
            pred = self._pred.get(state)
            if pred is None:
                break
            prev_state, edge = pred
            edges.append(edge)
            state = prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges
