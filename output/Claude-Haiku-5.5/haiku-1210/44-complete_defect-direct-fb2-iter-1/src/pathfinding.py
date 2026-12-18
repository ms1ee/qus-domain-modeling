"""Shortest-path computation on the subway graph using Dijkstra's algorithm."""

import math

from min_pq import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# In comprehensive mode, each transfer is treated as this many meters of extra cost.
TRANSFER_PENALTY_METERS = 1000.0
# Soft penalty (meters) applied to edges outside the preferred lines.
PREFERENCE_PENALTY_METERS = 500.0


class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum number of line changes allowed, or None for no limit.
        preferred_lines: List of line names that are preferred when routing.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None and (not isinstance(max_transfers, int) or max_transfers < 0):
            raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class ShortestPath:
    """Single-source shortest path computation.

    The algorithm is Dijkstra's algorithm driven by a binary-heap priority
    queue (O((V+E) log V)). The priority key depends on the configured mode:
      - shortest_distance: total distance in meters.
      - least_transfer:    (number of transfers, total distance).
      - comprehensive:     distance + TRANSFER_PENALTY_METERS per transfer.
    Line preferences add a soft penalty to edges outside the preferred lines,
    and the max_transfers limit prunes routes that exceed it.

    Attributes:
        dist_to: dict mapping station number -> actual travelled distance (meters).
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_node(source):
            raise ValueError(f"Source node {source} is not in the graph")
        self._graph = graph
        self._source = source
        self._config = config or PathfindingConfig()
        self.dist_to = {}
        self._key_to = {}
        self._transfers_to = {}
        self._last_line = {}
        self._edge_to = {}
        self._compute()

    def _make_key(self, dist, transfers, penalty):
        """Build the priority key for a label according to the query mode."""
        mode = self._config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, dist + penalty)
        if mode == MODE_COMPREHENSIVE:
            return dist + transfers * TRANSFER_PENALTY_METERS + penalty
        return dist + penalty

    def _compute(self):
        """Run Dijkstra's algorithm from the source node."""
        src = self._source
        self.dist_to[src] = 0.0
        self._transfers_to[src] = 0
        self._last_line[src] = None
        self._key_to[src] = self._make_key(0.0, 0, 0.0)

        pq = MinPQ()
        pq.insert(self._key_to[src], src)
        settled = set()
        max_transfers = self._config.max_transfers
        preferred = set(self._config.preferred_lines)

        while not pq.is_empty():
            _, u = pq.del_min()
            if u in settled:
                continue  # stale queue entry
            settled.add(u)
            prev_line = self._last_line[u]

            for edge in self._graph.adj(u):
                v = edge.other(u)
                if v in settled or v == u:
                    continue

                transfers = self._transfers_to[u]
                if prev_line is not None and edge.line != prev_line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue

                new_dist = self.dist_to[u] + edge.weight
                penalty = 0.0
                if preferred and edge.line not in preferred:
                    penalty = PREFERENCE_PENALTY_METERS
                key = self._make_key(new_dist, transfers, penalty)

                old_key = self._key_to.get(v)
                if old_key is None or key < old_key:
                    self._key_to[v] = key
                    self.dist_to[v] = new_dist
                    self._transfers_to[v] = transfers
                    self._last_line[v] = edge.line
                    self._edge_to[v] = edge
                    pq.insert(key, v)

    @property
    def source(self):
        """Source station number."""
        return self._source

    def has_path_to(self, target) -> bool:
        """Return True if `target` is reachable under the query constraints."""
        return target in self._key_to

    def distance_to(self, target) -> float:
        """Return the travelled distance in meters to `target`, or infinity if unreachable."""
        return self.dist_to.get(target, math.inf)

    def get_transfer_count(self, target) -> int:
        """Return the number of line changes on the path to `target` (0 if unreachable)."""
        return self._transfers_to.get(target, 0)

    def path_with_edges(self, target):
        """Reconstruct the path from the source to `target`.

        Returns:
            A tuple (station_numbers, edges). station_numbers runs from the source to
            the target inclusive; edges are the traversed Edge objects in order.
            If the target is unreachable, returns ([], []).
        """
        if target not in self._key_to:
            return [], []
        nodes = [target]
        edges = []
        current = target
        while current != self._source:
            edge = self._edge_to[current]
            edges.append(edge)
            current = edge.other(current)
            nodes.append(current)
        nodes.reverse()
        edges.reverse()
        return nodes, edges
