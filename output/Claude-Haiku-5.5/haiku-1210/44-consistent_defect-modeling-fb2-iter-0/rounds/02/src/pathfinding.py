"""Shortest path computation using Dijkstra's algorithm.

The search runs over states ``(station_number, current_line)`` so that line
changes (transfers) can be counted and limited. The priority queue is a
binary heap (``MinPQ``) giving O((V+E) log V) behaviour.

Connections are traversed in both directions, following the graph model in
the PRD (weighted undirected graph with adjacency lists).

Path modes:
    shortest_distance: minimise total distance (meters).
    least_transfer:    minimise number of transfers, then distance.
    comprehensive:     minimise distance + TRANSFER_PENALTY_METERS * transfers.
"""
import heapq
import itertools

from models import Edge

MODES = ("shortest_distance", "least_transfer", "comprehensive")

# Equivalent distance penalty for one transfer (roughly 5 minutes of travel
# at the 1.5 min/km estimate, i.e. about 3.3 km).
TRANSFER_PENALTY_METERS = 3000.0

# Soft penalty per ridden edge that is not on a preferred line.
PREFERENCE_PENALTY_METERS = 300.0


class PathfindingError(Exception):
    """Base error for path computation problems."""


class NoPathError(PathfindingError):
    """Raised when no route exists under the given constraints."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``MODES``.
        max_transfers: Maximum allowed transfers, or None for unlimited.
        preferred_lines: list of line names that are preferred.
    """

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        if mode not in MODES:
            raise ValueError(f"Unknown mode {mode!r}; expected one of {MODES}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class MinPQ:
    """Min priority queue implemented on a binary heap (``heapq``).

    Items with equal keys are served in insertion order.
    """

    def __init__(self):
        self._heap = []
        self._seq = itertools.count()

    def insert(self, key, item):
        heapq.heappush(self._heap, (key, next(self._seq), item))

    def del_min(self):
        """Remove and return the (key, item) pair with the smallest key."""
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def is_empty(self):
        return not self._heap

    def size(self):
        return len(self._heap)


class _Label:
    """Best-known label for a search state."""

    __slots__ = ("key", "dist", "transfers", "penalty", "prev", "edge")

    def __init__(self, key, dist, transfers, penalty, prev, edge):
        self.key = key
        self.dist = dist
        self.transfers = transfers
        self.penalty = penalty
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Dijkstra shortest path computation from a single source station.

    Attributes:
        dist_to: dict station number -> real distance (meters) of the best route.
        transfers_to: dict station number -> transfer count of the best route.
    """

    def __init__(self, graph, source, config=None):
        if source not in graph.adj:
            raise PathfindingError(f"Source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self.transfers_to = {}
        self._adjacency = self._build_adjacency(graph)
        self._labels = {}
        self._best = {}
        self._run()

    @staticmethod
    def _build_adjacency(graph):
        """Adjacency lists where every connection can be traversed both ways."""
        adjacency = {vertex: list(edges) for vertex, edges in graph.adj.items()}
        for edges in graph.adj.values():
            for edge in edges:
                adjacency.setdefault(edge.dest, []).append(
                    Edge(edge.dest, edge.source, edge.distance, edge.line)
                )
        return adjacency

    def _key(self, dist, transfers, penalty):
        """Comparison key for a label according to the configured mode.

        Every component is non-decreasing along a path, which keeps Dijkstra correct.
        """
        mode = self.config.mode
        if mode == "least_transfer":
            return (transfers, dist + penalty)
        if mode == "comprehensive":
            return (dist + penalty + TRANSFER_PENALTY_METERS * transfers, transfers)
        return (dist + penalty, transfers)

    def _run(self):
        start_state = (self.source, None)
        root = _Label(self._key(0.0, 0, 0.0), 0.0, 0, 0.0, None, None)
        self._labels[start_state] = root

        pq = MinPQ()
        pq.insert(root.key, start_state)
        done = set()
        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in done:
                continue
            done.add(state)
            label = self._labels[state]
            node, current_line = state

            for edge in self._adjacency.get(node, []):
                transfers = label.transfers
                if current_line is not None and edge.line != current_line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue
                penalty = label.penalty
                if preferred and edge.line not in preferred:
                    penalty += PREFERENCE_PENALTY_METERS
                dist = label.dist + edge.distance
                new_key = self._key(dist, transfers, penalty)
                new_state = (edge.dest, edge.line)
                if new_state in done:
                    continue
                existing = self._labels.get(new_state)
                if existing is None or new_key < existing.key:
                    self._labels[new_state] = _Label(new_key, dist, transfers, penalty, state, edge)
                    pq.insert(new_key, new_state)

        # Pick the best finalized state for every station.
        for state, label in self._labels.items():
            if state not in done:
                continue
            node = state[0]
            current = self._best.get(node)
            if current is None or label.key < self._labels[current].key:
                self._best[node] = state

        for node, state in self._best.items():
            self.dist_to[node] = self._labels[state].dist
            self.transfers_to[node] = self._labels[state].transfers

    def has_path_to(self, target):
        return target in self._best

    def path_with_edges(self, target):
        """Reconstruct the route from the source to ``target``.

        Returns:
            tuple[list[int], list[Edge]]: Station numbers and the edges used,
            both ordered from the source to the target (travel order).

        Raises:
            NoPathError: If the target is unreachable under the constraints.
        """
        if target not in self._best:
            raise NoPathError(f"No route to station {target}")
        state = self._best[target]
        nodes = []
        edges = []
        while state is not None:
            label = self._labels[state]
            nodes.append(state[0])
            if label.edge is not None:
                edges.append(label.edge)
            state = label.prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Number of line changes on the best route to ``target``."""
        if target not in self.transfers_to:
            raise NoPathError(f"No route to station {target}")
        return self.transfers_to[target]
