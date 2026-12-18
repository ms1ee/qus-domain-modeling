"""Shortest-path computation on the subway graph.

Implements Dijkstra's algorithm with a binary-heap priority queue (MinPQ),
path backtracking, transfer counting and support for maximum transfer limits
and line preferences.

Supported modes:
  * shortest_distance : minimise total travel distance (meters).
  * least_transfer    : minimise transfers first, then distance.
  * comprehensive     : distance plus a penalty per transfer.

Limitation: the maximum-transfer limit is enforced during label-setting
Dijkstra on station labels; it is a practical heuristic rather than an exact
constrained-path search.
"""

import heapq
import itertools
import math

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Distance-equivalent cost (meters) of one transfer in comprehensive mode.
TRANSFER_PENALTY_M = 1000.0
# Lexicographic weight of one transfer in least_transfer mode (dominates distance).
TRANSFER_LEXICOGRAPHIC_WEIGHT = 1e9
# Distance-equivalent cost (meters) of travelling on a non-preferred line.
LINE_PREFERENCE_PENALTY_M = 500.0


class MinPQ:
    """Min priority queue backed by a binary heap (heapq).

    Items with equal priority are dequeued in insertion order.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, priority, item):
        """Insert an item with the given priority."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self):
        """Remove and return (priority, item) with the smallest priority.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("priority queue is empty")
        priority, _, item = heapq.heappop(self._heap)
        return priority, item

    def min_priority(self):
        """Return the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self):
        return not self._heap

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """Configuration for path queries.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: List of preferred line names.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{mode}'; expected one of {VALID_MODES}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


def count_line_transfers(edges):
    """Count line changes along a sequence of consecutive edges."""
    return sum(1 for a, b in zip(edges, edges[1:]) if a.line != b.line)


class ShortestPath:
    """Dijkstra shortest-path computation from a single source station.

    Attributes:
        dist_to: dict station number -> total distance in meters.
        source: Source station number.
        config: PathfindingConfig in use.
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {source: 0}
        self.cost_to = {source: 0.0}
        self.transfers_to = {source: 0}
        self.penalty_to = {source: 0.0}
        self.edge_to = {}
        self._run()

    def _cost(self, distance, transfers, penalty):
        """Compute the optimisation key for a label according to the mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return transfers * TRANSFER_LEXICOGRAPHIC_WEIGHT + distance + penalty
        if mode == MODE_COMPREHENSIVE:
            return distance + transfers * TRANSFER_PENALTY_M + penalty
        return distance + penalty

    def _run(self):
        """Run Dijkstra's algorithm using the MinPQ priority queue."""
        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers
        pq = MinPQ()
        pq.insert(0.0, self.source)
        settled = set()

        while not pq.is_empty():
            _, v = pq.del_min()
            if v in settled:
                continue
            settled.add(v)
            for e in self.graph.adj(v):
                w = e.other(v)
                if w in settled:
                    continue
                transfer = 1 if (v != self.source and self.edge_to[v].line != e.line) else 0
                transfers = self.transfers_to[v] + transfer
                if max_transfers is not None and transfers > max_transfers:
                    continue
                distance = self.dist_to[v] + e.distance
                penalty = self.penalty_to[v]
                if preferred and e.line not in preferred:
                    penalty += LINE_PREFERENCE_PENALTY_M
                cost = self._cost(distance, transfers, penalty)
                if cost < self.cost_to.get(w, math.inf):
                    self.cost_to[w] = cost
                    self.dist_to[w] = distance
                    self.transfers_to[w] = transfers
                    self.penalty_to[w] = penalty
                    self.edge_to[w] = e
                    pq.insert(cost, w)

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the current constraints."""
        return target in self.dist_to

    def path_with_edges(self, target):
        """Return the station sequence and edge sequence from source to target.

        Returns:
            (list of station numbers, list of Edge). Both are empty if the
            target is unreachable.
        """
        if not self.has_path_to(target):
            return [], []
        nodes = [target]
        edges = []
        v = target
        while v != self.source:
            e = self.edge_to[v]
            edges.append(e)
            v = e.other(v)
            nodes.append(v)
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line transfers on the path to ``target``."""
        _, edges = self.path_with_edges(target)
        return count_line_transfers(edges)

    def get_transfer_points(self, target):
        """Return transfer points on the path to ``target``.

        Returns:
            List of (station number, from_line, to_line) tuples in path order.
        """
        nodes, edges = self.path_with_edges(target)
        points = []
        for i in range(1, len(edges)):
            if edges[i - 1].line != edges[i].line:
                points.append((nodes[i], edges[i - 1].line, edges[i].line))
        return points

    def distance_to(self, target):
        """Return the total distance (meters) to ``target``, or infinity."""
        return self.dist_to.get(target, math.inf)
