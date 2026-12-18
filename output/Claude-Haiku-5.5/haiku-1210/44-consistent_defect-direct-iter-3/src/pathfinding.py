"""Path calculation for the subway network.

Dijkstra's algorithm runs over states (station number, arrival line), which
lets the search account for line transfers. A transfer is an in-station
switch from one line to another and adds one to the transfer count.
A binary heap (MinPQ) is used as the priority queue, giving O((V+E) log V).
"""
import heapq
import itertools
from dataclasses import dataclass, field, replace
from typing import Optional

from models import line_key


MODES = ("shortest_distance", "least_transfer", "comprehensive")
TRANSFER_PENALTY_M = 1000      # score penalty per transfer in comprehensive mode (meters)
PREFERENCE_PENALTY_M = 500     # cost added to an edge that is not on a preferred line


class MinPQ:
    """Min priority queue implemented on a binary heap."""

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()  # tie-breaker so items are never compared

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

    def is_empty(self):
        return not self._heap

    def __len__(self):
        return len(self._heap)


@dataclass
class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of MODES.
        max_transfers: maximum allowed transfers, or None for no limit.
        preferred_lines: lines that are preferred when routing.
    """

    mode: str = "shortest_distance"
    max_transfers: Optional[int] = None
    preferred_lines: list = field(default_factory=list)


class _StateInfo:
    """Best-known information for one (station, line) search state."""

    __slots__ = ("node", "line", "cost", "distance", "transfers", "prev", "edge")

    def __init__(self, node, line, cost, distance, transfers, prev, edge):
        self.node = node            # station number
        self.line = line            # line of the last edge (None at the source)
        self.cost = cost            # accumulated distance cost incl. preference penalties
        self.distance = distance    # accumulated real distance (meters)
        self.transfers = transfers  # accumulated transfer count
        self.prev = prev            # predecessor state key
        self.edge = edge            # Edge used to reach this state (None for transfers)


class ShortestPath:
    """Single-source shortest path computation with Dijkstra's algorithm.

    Attributes:
        dist_to: dict station number -> real distance (meters) of the chosen path.
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        if self.config.mode not in MODES:
            raise ValueError(f"Unknown path mode: {self.config.mode}")
        if self.config.max_transfers is not None and self.config.max_transfers < 0:
            raise ValueError("max_transfers must be >= 0")
        if not self.graph.has_vertex(source):
            raise ValueError(f"Source station {source} is not in the network.")

        self._preferred = {line_key(line) for line in self.config.preferred_lines}
        self._states = {}   # (node, line) -> _StateInfo
        self._best = {}     # node -> best state key
        self.dist_to = {}
        self._run()

    # ----- cost model -----------------------------------------------------
    def _penalty(self, line):
        """Extra cost for using a line that is not preferred."""
        if not self._preferred:
            return 0
        return 0 if line_key(line) in self._preferred else PREFERENCE_PENALTY_M

    def _key(self, info):
        """Comparison key of a state according to the query mode."""
        mode = self.config.mode
        if mode == "least_transfer":
            return (info.transfers, info.cost)
        if mode == "comprehensive":
            return (info.cost + TRANSFER_PENALTY_M * info.transfers, info.cost)
        return (info.cost, info.transfers)  # shortest_distance

    # ----- Dijkstra -------------------------------------------------------
    def _relax(self, pq, settled, candidate):
        state_key = (candidate.node, candidate.line)
        if state_key in settled:
            return
        existing = self._states.get(state_key)
        key = self._key(candidate)
        if existing is None or key < self._key(existing):
            self._states[state_key] = candidate
            pq.insert(key, state_key)

    def _run(self):
        start_key = (self.source, None)
        start = _StateInfo(self.source, None, 0, 0, 0, None, None)
        self._states[start_key] = start

        pq = MinPQ()
        pq.insert(self._key(start), start_key)
        settled = set()
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            _, state_key = pq.del_min()
            if state_key in settled:
                continue
            settled.add(state_key)
            current = self._states[state_key]
            node, line = state_key

            # Travel along edges of the current line (any line from the source).
            for edge in self.graph.adjacent(node):
                if line is not None and edge.line != line:
                    continue
                penalty = self._penalty(edge.line)
                candidate = _StateInfo(
                    edge.dest,
                    edge.line,
                    current.cost + edge.weight + penalty,
                    current.distance + edge.weight,
                    current.transfers,
                    state_key,
                    edge,
                )
                self._relax(pq, settled, candidate)

            # Switch to another line at the same station (transfer).
            if line is not None:
                for other_line in self.graph.lines_of(node):
                    if other_line == line:
                        continue
                    new_transfers = current.transfers + 1
                    if max_transfers is not None and new_transfers > max_transfers:
                        continue
                    candidate = _StateInfo(
                        node,
                        other_line,
                        current.cost,
                        current.distance,
                        new_transfers,
                        state_key,
                        None,
                    )
                    self._relax(pq, settled, candidate)

        # Select the best state for every station.
        for state_key, info in self._states.items():
            node = state_key[0]
            current_best = self._best.get(node)
            if current_best is None or self._key(info) < self._key(self._states[current_best]):
                self._best[node] = state_key
        self.dist_to = {node: self._states[key].distance for node, key in self._best.items()}

    # ----- results --------------------------------------------------------
    def has_path(self, target):
        """True if the target station is reachable under the configuration."""
        return target in self._best

    def get_distance(self, target):
        return self.dist_to.get(target)

    def get_transfer_count(self, target):
        """Number of line transfers on the chosen path (0 if unreachable)."""
        if target not in self._best:
            return 0
        return self._states[self._best[target]].transfers

    def path_with_edges(self, target):
        """Return (station numbers in order, Edges in order) from source to target.

        Returns ([], []) if the target is unreachable.
        """
        if target not in self._best:
            return [], []
        edges = []
        key = self._best[target]
        while key is not None:
            info = self._states[key]
            if info.edge is not None:
                edges.append(info.edge)
            key = info.prev
        edges.reverse()
        stations = [self.source] + [edge.dest for edge in edges]
        return stations, edges


@dataclass
class PathResult:
    """Result of a path query."""

    station_numbers: list
    edges: list
    distance: float
    transfer_count: int
    mode: str

    def lines(self):
        """Distinct line names used by the path, in travel order."""
        result = []
        for edge in self.edges:
            if edge.line not in result:
                result.append(edge.line)
        return result


def find_path(graph, source, target, config=None):
    """Compute the path for the configured mode; returns None if no route exists."""
    config = config or PathfindingConfig()
    sp = ShortestPath(graph, source, config)
    if not sp.has_path(target):
        return None
    stations, edges = sp.path_with_edges(target)
    return PathResult(
        station_numbers=stations,
        edges=edges,
        distance=sp.get_distance(target),
        transfer_count=sp.get_transfer_count(target),
        mode=config.mode,
    )


def _find_with_mode(graph, source, target, config, mode):
    base = config or PathfindingConfig()
    return find_path(graph, source, target, replace(base, mode=mode))


def find_shortest_distance_path(graph, source, target, config=None):
    """Shortest-distance path (minimises total distance)."""
    return _find_with_mode(graph, source, target, config, "shortest_distance")


def find_least_transfer_path(graph, source, target, config=None):
    """Minimum-transfer path (minimises transfers, then distance)."""
    return _find_with_mode(graph, source, target, config, "least_transfer")


def find_comprehensive_path(graph, source, target, config=None):
    """Comprehensive optimal path (distance plus a penalty per transfer)."""
    return _find_with_mode(graph, source, target, config, "comprehensive")
