"""Shortest path computation using Dijkstra's algorithm with a binary-heap priority queue."""

import heapq
import itertools
import math

from models import Graph, Path

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Cost added per line change. In least_transfer mode it dominates distance,
# so transfers are minimised first and distance second.
LEAST_TRANSFER_PENALTY_M = 1.0e9
# Composite score: one transfer is worth about 5 minutes = 3.33 km at 1.5 min/km.
COMPREHENSIVE_TRANSFER_PENALTY_M = 3333.0
# Cost added for each edge that is not on a preferred line.
LINE_PREFERENCE_PENALTY_M = 500.0


class PathNotFoundError(ValueError):
    """Raised when no route satisfies the query constraints."""


class PathfindingConfig:
    """Query settings for path computation.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: Lines preferred by the passenger (list of names).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}'. Valid modes: {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])

    @property
    def transfer_penalty(self):
        """Cost added per line change for the configured mode."""
        if self.mode == MODE_LEAST_TRANSFER:
            return LEAST_TRANSFER_PENALTY_M
        if self.mode == MODE_COMPREHENSIVE:
            return COMPREHENSIVE_TRANSFER_PENALTY_M
        return 0.0

    def __repr__(self):
        return (f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
                f"preferred_lines={self.preferred_lines!r})")


class MinPQ:
    """Min priority queue backed by a binary heap (heapq).

    Items with equal priority are returned in insertion order.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    @property
    def size(self):
        """Number of entries currently in the queue."""
        return len(self._heap)

    def is_empty(self):
        """Return True if the queue has no entries."""
        return not self._heap

    def insert(self, priority, item):
        """Insert an item with the given priority in O(log n)."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self):
        """Remove and return (priority, item) with the smallest priority in O(log n)."""
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        priority, _, item = heapq.heappop(self._heap)
        return priority, item


class ShortestPath:
    """Dijkstra's algorithm from a single source station.

    The search cost of an edge is its distance plus the penalties required by
    the configured mode (transfer penalty and line preference penalty). The
    transfer count is tracked per station label so that max_transfers can be
    enforced during the search.

    Attributes:
        dist_to: dict mapping station number -> search cost of the best route.
        edge_to: dict mapping station number -> Edge used to reach it.
    """

    def __init__(self, graph, source, config=None):
        if not isinstance(graph, Graph):
            raise TypeError("graph must be a Graph instance")
        if not graph.has_node(source):
            raise ValueError(f"Source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self.edge_to = {}
        self._transfers = {}
        self._last_line = {}
        self._run()

    def _run(self):
        """Execute Dijkstra's algorithm with lazy deletion in the priority queue."""
        penalty = self.config.transfer_penalty
        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        self.dist_to[self.source] = 0.0
        self._transfers[self.source] = 0
        self._last_line[self.source] = None

        pq = MinPQ()
        pq.insert(0.0, self.source)
        settled = set()

        while not pq.is_empty():
            cost, v = pq.del_min()
            if v in settled or cost > self.dist_to[v]:
                continue  # stale queue entry
            settled.add(v)

            for edge in self.graph.adjacent(v):
                w = edge.dest
                if w in settled:
                    continue

                switch = self._last_line[v] is not None and self._last_line[v] != edge.line
                transfers = self._transfers[v] + (1 if switch else 0)
                if max_transfers is not None and transfers > max_transfers:
                    continue

                step = edge.weight
                if switch:
                    step += penalty
                if preferred and edge.line not in preferred:
                    step += LINE_PREFERENCE_PENALTY_M

                candidate = cost + step
                if candidate < self.dist_to.get(w, math.inf):
                    self.dist_to[w] = candidate
                    self.edge_to[w] = edge
                    self._transfers[w] = transfers
                    self._last_line[w] = edge.line
                    pq.insert(candidate, w)

    def has_path_to(self, target):
        """Return True if the target station is reachable under the constraints."""
        return target in self.dist_to

    def path_with_edges(self, target):
        """Backtrack the route from the source to the target.

        Returns:
            (list of station numbers, list of Edge objects) in travel order.

        Raises:
            PathNotFoundError: If the target is unreachable.
        """
        if target not in self.dist_to:
            raise PathNotFoundError(f"No path found to station {target}")
        nodes = [target]
        edges = []
        current = target
        while current != self.source:
            edge = self.edge_to[current]
            edges.append(edge)
            current = edge.source
            nodes.append(current)
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the route to the target."""
        _, edges = self.path_with_edges(target)
        return sum(1 for i in range(1, len(edges)) if edges[i - 1].line != edges[i].line)


def compute_route(graph, source, target, config, number_to_name):
    """Compute the route between two station numbers and wrap it as a Path.

    Args:
        graph: The subway Graph.
        source: Starting station number.
        target: Ending station number.
        config: PathfindingConfig (or None for defaults).
        number_to_name: dict mapping station number -> station name.

    Returns:
        Path: The computed route.

    Raises:
        PathNotFoundError: If no route satisfies the constraints.
    """
    search = ShortestPath(graph, source, config)
    if not search.has_path_to(target):
        raise PathNotFoundError("No route found between the given stations within the constraints")
    numbers, edges = search.path_with_edges(target)
    names = [number_to_name[n] for n in numbers]
    return Path(numbers, names, edges)
