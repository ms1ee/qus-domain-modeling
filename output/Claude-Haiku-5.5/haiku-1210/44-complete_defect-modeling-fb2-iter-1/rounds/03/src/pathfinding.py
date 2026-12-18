"""Shortest path computation on the subway graph.

Implements:
    * MinPQ          - binary heap based min priority queue
    * PathfindingConfig - query mode, transfer limit and line preferences
    * ShortestPath   - Dijkstra's algorithm with path backtracking

Complexity: Dijkstra with the heap-based MinPQ runs in O((V + E) log V).
"""

import heapq
import itertools
import math


VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")


class PathNotFoundError(Exception):
    """Raised when no route satisfies the query constraints."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode:            one of VALID_MODES
                         - shortest_distance: minimise total distance
                         - least_transfer:    minimise transfers, then distance
                         - comprehensive:     distance plus a penalty per transfer
        max_transfers:   maximum allowed number of transfers, None means unlimited
        preferred_lines: list of line names; edges on other lines are penalised
                         in modes other than shortest_distance
    """

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(
                f"Unsupported mode '{mode}', choose from {', '.join(VALID_MODES)}"
            )
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])

    def __repr__(self):
        return (
            f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
            f"preferred_lines={self.preferred_lines!r})"
        )


class MinPQ:
    """Min priority queue implemented on top of a binary heap.

    Items with equal keys are returned in insertion order thanks to a
    monotonically increasing counter used as tie-breaker.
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
            raise IndexError("del_min from an empty priority queue")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("min_key from an empty priority queue")
        return self._heap[0][0]

    def is_empty(self):
        return not self._heap

    def size(self):
        return len(self._heap)

    def __len__(self):
        return len(self._heap)


class ShortestPath:
    """Single-source shortest paths on a Graph using Dijkstra's algorithm.

    Attributes:
        dist_to:  dict mapping reachable station number -> physical distance (meters)
                  of the path found from the source
        edge_to:  dict mapping station number -> last Edge of the path found

    The search key ("cost") depends on the configured mode; ``dist_to`` always
    reports the real travelled distance of the chosen path.
    """

    LEAST_TRANSFER_WEIGHT = 1e9   # cost added per transfer in least_transfer mode
    TRANSFER_PENALTY_M = 1000.0   # cost added per transfer in comprehensive mode
    PREFERENCE_PENALTY_M = 500.0  # cost added for edges outside preferred lines

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Unknown source station number: {source}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {source: 0.0}
        self.edge_to = {}
        self._cost_to = {source: 0.0}
        self._transfers_to = {source: 0}
        self._run()

    # ----- search ------------------------------------------------------------
    def _step_cost(self, edge, transfer):
        """Return the search cost of traversing ``edge``."""
        mode = self.config.mode
        cost = edge.weight
        if transfer:
            if mode == "least_transfer":
                cost += self.LEAST_TRANSFER_WEIGHT
            elif mode == "comprehensive":
                cost += self.TRANSFER_PENALTY_M
        preferred = self.config.preferred_lines
        if mode != "shortest_distance" and preferred and edge.line not in preferred:
            cost += self.PREFERENCE_PENALTY_M
        return cost

    def _run(self):
        """Execute Dijkstra's algorithm with lazy deletion in the priority queue."""
        pq = MinPQ()
        pq.insert(0.0, self.source)
        finalized = set()
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            cost_u, u = pq.del_min()
            if u in finalized:
                continue  # stale queue entry
            finalized.add(u)
            incoming = self.edge_to.get(u)

            for edge in self.graph.adj(u):
                v = edge.dest
                if v in finalized:
                    continue
                # A transfer happens when the passenger changes line at u.
                transfer = incoming is not None and incoming.line != edge.line
                new_transfers = self._transfers_to[u] + (1 if transfer else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                new_cost = cost_u + self._step_cost(edge, transfer)
                if new_cost < self._cost_to.get(v, math.inf):
                    self._cost_to[v] = new_cost
                    self.dist_to[v] = self.dist_to[u] + edge.weight
                    self._transfers_to[v] = new_transfers
                    self.edge_to[v] = edge
                    pq.insert(new_cost, v)

    # ----- queries -----------------------------------------------------------
    def has_path_to(self, target):
        """Return True if ``target`` is reachable from the source."""
        return target in self.dist_to

    def path_with_edges(self, target):
        """Return ``(stations, edges)`` for the path from source to ``target``.

        ``stations`` is the ordered list of station numbers (source first),
        ``edges`` the ordered list of Edge objects between consecutive stations.
        """
        if not self.has_path_to(target):
            raise PathNotFoundError(f"No path from station {self.source} to station {target}")
        nodes = [target]
        edges = []
        v = target
        while v != self.source:
            edge = self.edge_to[v]
            edges.append(edge)
            v = edge.source
            nodes.append(v)
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes along the path to ``target``."""
        _, edges = self.path_with_edges(target)
        return sum(1 for prev, nxt in zip(edges, edges[1:]) if prev.line != nxt.line)
