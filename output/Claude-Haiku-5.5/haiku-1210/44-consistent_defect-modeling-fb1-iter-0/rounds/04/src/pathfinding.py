"""
Path calculation for the subway network.

Implements Dijkstra's shortest path algorithm with a simple heap-based
minimum priority queue (MinPQ). Three query modes are supported:

* ``shortest_distance`` – minimise the total distance in meters.
* ``least_transfer``    – minimise the number of line changes, using distance
                          as a tie breaker.
* ``comprehensive``     – minimise a composite score equal to estimated travel
                          time (1.5 minutes per km plus 5 minutes per transfer).

Line changes are detected from the lines of consecutive edges; a line change at
a station is a transfer and is only possible at stations served by several lines.
"""

import heapq
import itertools
from dataclasses import dataclass, field

try:
    # Works when this module is imported as part of the ``src`` package.
    from .models import Edge, Graph
except ImportError:
    # Works when the ``src`` directory itself is on sys.path.
    from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0
# Large weight so that one extra transfer always outweighs any distance gain.
TRANSFER_WEIGHT_M = 1e9
# Extra cost (fraction of the base cost) for edges outside preferred lines.
NON_PREFERRED_PENALTY = 0.5


@dataclass
class PathfindingConfig:
    """
    Configuration of a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: Lines that are preferred; edges on other lines get a penalty.
    """

    mode: str = MODE_SHORTEST_DISTANCE
    max_transfers: int | None = None
    preferred_lines: list = field(default_factory=list)

    def __post_init__(self):
        if self.mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode '{self.mode}'")
        if self.max_transfers is not None and self.max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")


class MinPQ:
    """
    Minimum priority queue implemented on top of a binary heap.

    Ties on the key are resolved by insertion order, so values never need
    to be comparable.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, value):
        """Insert a value with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), value))

    def del_min(self):
        """Remove and return the (key, value) pair with the smallest key."""
        if not self._heap:
            raise IndexError("MinPQ is empty")
        key, _, value = heapq.heappop(self._heap)
        return key, value

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("MinPQ is empty")
        return self._heap[0][0]

    def is_empty(self):
        """Return True when the queue holds no elements."""
        return not self._heap

    def size(self):
        """Return the number of elements in the queue."""
        return len(self._heap)


class ShortestPath:
    """
    Single-source shortest path computation using Dijkstra's algorithm.

    After construction the following attributes are available:
        dist_to: station number -> accumulated cost for the selected mode.
        meters_to: station number -> accumulated distance in meters.
        transfers_to: station number -> number of transfers on the best path.
        edge_to: station number -> incoming Edge on the best path.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Source station '{source}' is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self._preferred = set(self.config.preferred_lines)

        self.dist_to = {}
        self.meters_to = {}
        self.transfers_to = {}
        self.edge_to = {}
        self._run()

    # ----- cost model --------------------------------------------------------
    def _penalty_factor(self, edge):
        """Multiplicative factor applied to an edge cost for line preference."""
        if not self._preferred or edge.line in self._preferred:
            return 1.0
        return 1.0 + NON_PREFERRED_PENALTY

    def _step_cost(self, edge):
        """Cost of traversing one edge, depending on the query mode."""
        factor = self._penalty_factor(edge)
        if self.config.mode == MODE_COMPREHENSIVE:
            return edge.distance / 1000.0 * MINUTES_PER_KM * factor
        # shortest_distance and least_transfer both use meters as base weight.
        return edge.distance * factor

    def _transfer_cost(self):
        """Extra cost incurred by changing lines at a transfer station."""
        if self.config.mode == MODE_LEAST_TRANSFER:
            return TRANSFER_WEIGHT_M
        if self.config.mode == MODE_COMPREHENSIVE:
            return MINUTES_PER_TRANSFER
        return 0.0

    # ----- Dijkstra ----------------------------------------------------------
    def _run(self):
        """Execute Dijkstra's algorithm from the source station."""
        self.dist_to[self.source] = 0.0
        self.meters_to[self.source] = 0.0
        self.transfers_to[self.source] = 0

        pq = MinPQ()
        pq.insert(0.0, self.source)
        settled = set()
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            _, vertex = pq.del_min()
            if vertex in settled:
                continue  # stale queue entry
            settled.add(vertex)

            for edge in self.graph.adj(vertex):
                target = edge.dest
                if target in settled:
                    continue

                # A transfer happens when the line changes at an intermediate station.
                is_transfer = (vertex != self.source
                               and self.edge_to[vertex].line != edge.line)
                new_transfers = self.transfers_to[vertex] + (1 if is_transfer else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                cost = self.dist_to[vertex] + self._step_cost(edge)
                if is_transfer:
                    cost += self._transfer_cost()

                if target not in self.dist_to or cost < self.dist_to[target]:
                    self.dist_to[target] = cost
                    self.meters_to[target] = self.meters_to[vertex] + edge.distance
                    self.transfers_to[target] = new_transfers
                    self.edge_to[target] = edge
                    pq.insert(cost, target)

    # ----- queries -----------------------------------------------------------
    def has_path_to(self, target):
        """Return True if the target station can be reached from the source."""
        return target in self.dist_to

    def path_with_edges(self, target):
        """
        Reconstruct the path by backtracking from the target to the source.

        Returns:
            tuple: (list of station numbers ordered from target back to source,
                    list of Edge objects ordered from the last edge back to the first).
            If the target is unreachable, both lists are empty.
        """
        if not self.has_path_to(target):
            return [], []

        stations = [target]
        edges = []
        vertex = target
        while vertex != self.source:  # backtrack from target to source
            edge = self.edge_to[vertex]
            edges.append(edge)
            stations.append(edge.source)
            vertex = edge.source
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of transfers on the best path to the target."""
        return self.transfers_to.get(target, 0)

    def get_distance_meters(self, target):
        """Return the total distance in meters on the best path to the target."""
        return self.meters_to.get(target, 0.0)
