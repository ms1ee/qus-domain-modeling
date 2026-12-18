"""Shortest-path computation over the subway graph.

Dijkstra's algorithm is run on search states (station, arrival_line) so that
line changes (transfers) can be counted and penalised precisely.  The priority
queue is a binary heap (MinPQ), giving O((V+E) log V) behaviour.
"""

import heapq
import itertools

from models import Graph

# Penalty (in meter-equivalents) added to the cost of every line change.
TRANSFER_PENALTY = {
    "shortest_distance": 0.0,       # distance only
    "least_transfer": 1e7,          # transfers dominate, distance breaks ties
    "comprehensive": 3000.0,        # about 2 km per transfer in the composite score
}

# Penalty (meter-equivalents) for each edge not on a preferred line.
PREFERENCE_PENALTY = 500.0

MODES = tuple(TRANSFER_PENALTY.keys())


class NoPathError(Exception):
    """Raised when no route exists (or none satisfies the transfer limit)."""


class PathfindingConfig:
    """Configuration for path queries.

    Attributes:
        mode: One of 'shortest_distance', 'least_transfer', 'comprehensive'.
            Defaults to 'shortest_distance'.
        max_transfers: Maximum allowed transfers, or None for unlimited.
        preferred_lines: List of preferred line names. Edges on other lines
            receive a small penalty when this list is non-empty.
    """

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        if mode not in MODES:
            raise ValueError(f"unsupported mode '{mode}', choose from {MODES}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class MinPQ:
    """Min priority queue implemented with a binary heap."""

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()  # tie-breaker, keeps items unordered

    def insert(self, key, item):
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return (key, item) with the smallest key."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self):
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self) -> bool:
        return not self._heap

    def size(self) -> int:
        return len(self._heap)

    def __len__(self):
        return len(self._heap)


class _Label:
    """Best known information about a search state."""

    __slots__ = ("cost", "distance", "transfers", "prev_state", "prev_edge")

    def __init__(self, cost, distance, transfers, prev_state, prev_edge):
        self.cost = cost
        self.distance = distance
        self.transfers = transfers
        self.prev_state = prev_state
        self.prev_edge = prev_edge


class ShortestPath:
    """Single-source shortest path computation using Dijkstra's algorithm.

    Attributes:
        dist_to: dict mapping station number -> physical distance (meters)
            of the best path from the source to that station.
    """

    def __init__(self, graph: Graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._labels = {}   # state (station, arrival_line) -> _Label
        self._best = {}     # station -> best state reaching it
        self._search()

    def _edge_cost(self, edge, transfer):
        """Composite cost of traversing an edge under the current configuration."""
        cost = edge.weight
        if transfer:
            cost += TRANSFER_PENALTY[self.config.mode]
        prefs = self.config.preferred_lines
        if prefs and edge.line not in prefs:
            cost += PREFERENCE_PENALTY
        return cost

    def _search(self):
        start = (self.source, None)
        self._labels[start] = _Label(0.0, 0, 0, None, None)
        pq = MinPQ()
        pq.insert(0.0, start)
        settled = set()
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            station, prev_line = state
            label = self._labels[state]

            for edge in self.graph.adjacent(station):
                transfer = prev_line is not None and edge.line != prev_line
                transfers = label.transfers + (1 if transfer else 0)
                if max_transfers is not None and transfers > max_transfers:
                    continue
                new_cost = label.cost + self._edge_cost(edge, transfer)
                new_state = (edge.dest, edge.line)
                if new_state in settled:
                    continue
                existing = self._labels.get(new_state)
                if existing is None or new_cost < existing.cost:
                    self._labels[new_state] = _Label(
                        new_cost, label.distance + edge.distance, transfers, state, edge
                    )
                    pq.insert(new_cost, new_state)

        # Pick the cheapest arrival state for each station.
        for state in settled:
            station = state[0]
            current = self._best.get(station)
            if current is None or self._labels[state].cost < self._labels[current].cost:
                self._best[station] = state
        for station, state in self._best.items():
            self.dist_to[station] = self._labels[state].distance

    def has_path_to(self, target) -> bool:
        return target in self._best

    def path_with_edges(self, target):
        """Return the best path from the source to target in travel order.

        Returns:
            (stations, edges): station numbers and edges ordered from the
            source (first) to the target (last). Station list has one more
            element than the edge list. Both are empty when the target is
            unreachable.
        """
        state = self._best.get(target)
        if state is None:
            return [], []
        stations_rev = []
        edges_rev = []
        while state is not None:
            label = self._labels[state]
            stations_rev.append(state[0])
            if label.prev_edge is not None:
                edges_rev.append(label.prev_edge)
            state = label.prev_state
        return list(reversed(stations_rev)), list(reversed(edges_rev))

    def get_transfer_count(self, target) -> int:
        """Number of line changes on the best path to target (0 if unreachable)."""
        state = self._best.get(target)
        if state is None:
            return 0
        return self._labels[state].transfers


class Route:
    """A computed route in travel order (source to destination)."""

    def __init__(self, stations, edges, mode):
        self.stations = list(stations)  # station numbers, source first
        self.edges = list(edges)        # edges, source first
        self.mode = mode

    @property
    def distance(self) -> int:
        """Total physical distance in meters."""
        return sum(e.distance for e in self.edges)

    @property
    def transfer_count(self) -> int:
        """Number of line changes along the route."""
        return sum(
            1 for i in range(1, len(self.edges)) if self.edges[i - 1].line != self.edges[i].line
        )

    @property
    def lines(self) -> list:
        """Ordered unique list of lines used by the route."""
        seen = []
        for edge in self.edges:
            if edge.line not in seen:
                seen.append(edge.line)
        return seen


def find_route(graph: Graph, source, target, config=None) -> Route:
    """Compute the best route between two station numbers.

    Raises:
        NoPathError: If the target cannot be reached under the configuration.
    """
    if source == target:
        raise NoPathError("source and destination are the same station")
    config = config if config is not None else PathfindingConfig()
    sp = ShortestPath(graph, source, config)
    if not sp.has_path_to(target):
        if config.max_transfers is not None:
            raise NoPathError(
                f"no route found within the transfer limit of {config.max_transfers}"
            )
        raise NoPathError("no route found between the given stations")
    stations, edges = sp.path_with_edges(target)
    return Route(stations, edges, config.mode)
