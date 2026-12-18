"""Shortest path computation based on Dijkstra's algorithm.

The search runs over states (station, current line, transfers). A transfer is
counted whenever consecutive edges belong to different lines at a station.
Connections are traversed in both directions, because subway lines are
operated in both directions. Three query modes are supported:
    shortest_distance : minimise total distance (meters)
    least_transfer    : minimise transfers, then distance
    comprehensive     : minimise distance plus a penalty per transfer
"""

import heapq
import itertools
from dataclasses import dataclass, field

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")

# Penalty (in meters) added per transfer in comprehensive mode.
TRANSFER_PENALTY_METERS = 1500.0
# Penalty (in meters) added to segments on lines not in the preference list.
PREFERRED_LINE_PENALTY_METERS = 300.0


class PathCalculationError(Exception):
    """Raised when a path query cannot be processed."""


class PathfindingConfig:
    """Settings for a path query.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum number of allowed transfers, or None for no limit.
        preferred_lines: list of preferred line names.
    """

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []

    def validate(self):
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in VALID_MODES:
            raise ValueError(
                f"Unsupported mode '{self.mode}'; expected one of {', '.join(VALID_MODES)}"
            )
        if self.max_transfers is not None:
            if (isinstance(self.max_transfers, bool)
                    or not isinstance(self.max_transfers, int)
                    or self.max_transfers < 0):
                raise ValueError("max_transfers must be a non-negative integer or None")
        if not all(isinstance(line, str) for line in self.preferred_lines):
            raise ValueError("preferred_lines must contain only strings")


class MinPQ:
    """Binary-heap based min priority queue (ties are broken by insertion order)."""

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, priority, item):
        """Insert an item with the given priority."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self):
        """Remove and return (priority, item) with the smallest priority."""
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        priority, _, item = heapq.heappop(self._heap)
        return priority, item

    def is_empty(self):
        """Return True when the queue holds no items."""
        return not self._heap

    def __len__(self):
        return len(self._heap)


class ShortestPath:
    """Dijkstra shortest path computation from a single source station.

    Attributes:
        dist_to: dict station number -> distance (meters) of the chosen path.
        transfers_to: dict station number -> number of transfers on the chosen path.
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.config.validate()
        if not graph.has_vertex(source):
            raise PathCalculationError(f"Unknown source station number: {source}")

        self.dist_to = {}
        self.transfers_to = {}
        self._best_state = {}
        self._parent = {}
        self._adj = self._build_adjacency()
        self._run()

    def _build_adjacency(self):
        """Build traversal adjacency: each connection can be used in both directions.

        Returns:
            dict station number -> list of (neighbor station number, Edge).
        """
        adj = {}
        for vertex in self.graph.vertices():
            adj[vertex] = []
        for edge in self.graph.edges():
            adj.setdefault(edge.source, []).append((edge.dest, edge))
            adj.setdefault(edge.dest, []).append((edge.source, edge))
        return adj

    def _state_key(self, station, line, transfers):
        """Build the search state key; transfers are part of the state only when limited."""
        transfer_part = transfers if self.config.max_transfers is not None else 0
        return (station, line, transfer_part)

    def _priority(self, transfers, accumulated):
        """Priority (cost) tuple of a label according to the query mode."""
        mode = self.config.mode
        if mode == "shortest_distance":
            return (accumulated,)
        if mode == "least_transfer":
            return (transfers, accumulated)
        # comprehensive
        return (accumulated + TRANSFER_PENALTY_METERS * transfers,)

    def _run(self):
        """Run Dijkstra's algorithm with a binary-heap priority queue."""
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        start = self._state_key(self.source, None, 0)
        # state -> (transfers, accumulated cost in meters, real distance in meters)
        labels = {start: (0, 0.0, 0)}
        best_priority = {start: self._priority(0, 0.0)}
        pq = MinPQ()
        pq.insert(best_priority[start], start)
        settled = set()

        while not pq.is_empty():
            priority, state = pq.del_min()
            if state in settled or priority > best_priority[state]:
                continue
            settled.add(state)

            station, line, _ = state
            transfers, accumulated, real_dist = labels[state]

            # The first settled state of a station has the minimum priority there.
            if station not in self.dist_to:
                self.dist_to[station] = real_dist
                self.transfers_to[station] = transfers
                self._best_state[station] = state

            for neighbor, edge in self._adj.get(station, ()):
                new_transfers = transfers
                if line is not None and edge.line != line:
                    new_transfers += 1
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                step = edge.weight
                if preferred and edge.line not in preferred:
                    step += PREFERRED_LINE_PENALTY_METERS
                new_accumulated = accumulated + step
                new_real = real_dist + edge.weight

                new_state = self._state_key(neighbor, edge.line, new_transfers)
                if new_state in settled:
                    continue
                new_priority = self._priority(new_transfers, new_accumulated)
                old = best_priority.get(new_state)
                if old is None or new_priority < old:
                    best_priority[new_state] = new_priority
                    labels[new_state] = (new_transfers, new_accumulated, new_real)
                    self._parent[new_state] = (state, edge)
                    pq.insert(new_priority, new_state)

    def has_path_to(self, target):
        """Return True if the target station is reachable from the source."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Reconstruct the path by backtracking from the target to the source.

        The sequence is ordered from the end (target) to the start (source), as
        produced by backtracking; the edges are in the same order.

        Returns:
            (list of station numbers from target to source, list of Edge objects).
            Both lists are empty if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        stations = [target]
        edges = []
        while state in self._parent:
            prev_state, edge = self._parent[state]
            edges.append(edge)
            stations.append(prev_state[0])
            state = prev_state
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of transfers on the path to the target (0 if unknown)."""
        return self.transfers_to.get(target, 0)


@dataclass
class PathResult:
    """Result of a path query.

    stations and edges are ordered from the end station back to the start station.
    """

    source: int
    target: int
    stations: list = field(default_factory=list)
    edges: list = field(default_factory=list)
    distance: int = 0
    transfers: int = 0
    reachable: bool = False


def query_path(graph, source, target, config=None):
    """Compute the best route between two station numbers.

    Returns:
        PathResult describing the route (reachable=False if no route exists).
    """
    sp = ShortestPath(graph, source, config)
    if not sp.has_path_to(target):
        return PathResult(source=source, target=target, reachable=False)
    stations, edges = sp.path_with_edges(target)
    return PathResult(
        source=source,
        target=target,
        stations=stations,
        edges=edges,
        distance=int(sp.dist_to[target]),
        transfers=sp.get_transfer_count(target),
        reachable=True,
    )
