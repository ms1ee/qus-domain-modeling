"""Path calculation: Dijkstra's shortest path with transfer-aware labels.

Three query modes are supported:

* ``shortest_distance``: minimise the total distance in meters.
* ``least_transfer``: minimise the number of line changes, then distance.
* ``comprehensive``: minimise a composite score
  ``distance + TRANSFER_PENALTY_METERS * transfers``.

A ``line preference`` adds a penalty to edges that are not on the preferred
lines when comparing routes (the reported distance stays physical).
A ``max_transfers`` limit prunes any route that needs more line changes.
"""

import heapq
import itertools

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Composite-score weight of one transfer, expressed in meters.
TRANSFER_PENALTY_METERS = 1500.0
# Comparison penalty for travelling on a line that is not preferred, in meters.
NON_PREFERRED_LINE_PENALTY_METERS = 800.0


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum allowed number of line changes, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unsupported mode {mode!r}; expected one of {VALID_MODES}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class MinPQ:
    """Binary-heap min priority queue with insertion-order tie breaking."""

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, item, priority):
        """Insert an item with the given priority (lower is served first)."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self):
        """Remove and return ``(item, priority)`` with the smallest priority."""
        if not self._heap:
            raise IndexError("priority queue underflow")
        priority, _, item = heapq.heappop(self._heap)
        return item, priority

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    def size(self):
        """Return the number of items in the queue."""
        return len(self._heap)


class ShortestPath:
    """Single-source shortest path search over a ``Graph``.

    Attributes:
        dist_to: Mapping from reached station number to physical distance (meters).
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_node(source):
            raise ValueError(f"source station {source!r} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._cost = {}
        self._transfers = {}
        self._edge_to = {}
        self._last_line = {}
        self._priority_of = {}
        self._run()

    def _priority(self, distance, cost, transfers):
        """Build the comparison key of a label according to the query mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, cost, distance)
        if mode == MODE_COMPREHENSIVE:
            return (cost + TRANSFER_PENALTY_METERS * transfers, distance, transfers)
        return (cost, transfers, distance)

    def _run(self):
        """Run Dijkstra's algorithm from the source station."""
        config = self.config
        preferred = set(config.preferred_lines)

        self.dist_to[self.source] = 0.0
        self._cost[self.source] = 0.0
        self._transfers[self.source] = 0
        self._last_line[self.source] = None
        self._priority_of[self.source] = self._priority(0.0, 0.0, 0)

        pq = MinPQ()
        pq.insert(self.source, self._priority_of[self.source])
        settled = set()

        while not pq.is_empty():
            node, _ = pq.del_min()
            if node in settled:
                continue
            settled.add(node)
            prev_line = self._last_line.get(node)

            for edge in self.graph.neighbors(node):
                nxt = edge.dest
                if nxt in settled:
                    continue

                # A transfer happens when the line changes at the current station.
                transfers = self._transfers[node]
                if prev_line is not None and edge.line != prev_line:
                    transfers += 1
                if config.max_transfers is not None and transfers > config.max_transfers:
                    continue

                distance = self.dist_to[node] + edge.distance
                penalty = 0.0
                if preferred and edge.line not in preferred:
                    penalty = NON_PREFERRED_LINE_PENALTY_METERS
                cost = self._cost[node] + edge.distance + penalty

                priority = self._priority(distance, cost, transfers)
                if nxt not in self._priority_of or priority < self._priority_of[nxt]:
                    self._priority_of[nxt] = priority
                    self.dist_to[nxt] = distance
                    self._cost[nxt] = cost
                    self._transfers[nxt] = transfers
                    self._edge_to[nxt] = edge
                    self._last_line[nxt] = edge.line
                    pq.insert(nxt, priority)

    def has_path_to(self, target):
        """Return True if ``target`` is reachable from the source."""
        return target == self.source or target in self._edge_to

    def path_with_edges(self, target):
        """Reconstruct the path from the source to ``target``.

        Returns:
            tuple: ``(stations, edges)`` where ``stations`` is the list of station
            numbers from source to target and ``edges`` is the list of ``Edge``
            objects traversed. Both are empty lists when the target is unreachable.
        """
        if target == self.source:
            return [self.source], []
        if target not in self._edge_to:
            return [], []
        edges = []
        node = target
        while node != self.source:
            edge = self._edge_to[node]
            edges.append(edge)
            node = edge.source
        edges.reverse()
        stations = [self.source] + [edge.dest for edge in edges]
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to ``target`` (0 if unknown)."""
        return self._transfers.get(target, 0)
