"""Shortest-path computation over the subway graph (Dijkstra's algorithm).

The search runs over states ``(station, arriving line, transfers so far)``.
This lets the cost of a route depend on the number of line changes, which is
needed for the minimum-transfer and comprehensive modes, while the public
API still reports results per station.

Modes:
    shortest_distance : minimise total distance (meters)
    least_transfer    : minimise transfers, then distance
    comprehensive     : minimise the composite time score
                        (1.5 min per km + 5 min per transfer)

Preferred lines act as a tie-breaker: among otherwise equal routes, the one
using fewer edges outside the preferred lines wins.
"""

import heapq
import itertools

try:
    from .fare_calculator import calculate_estimated_time
except ImportError:  # executed when src/ is on sys.path directly
    from fare_calculator import calculate_estimated_time

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")


class PathNotFoundError(LookupError):
    """Raised when no path satisfies the query constraints."""


class PathfindingConfig:
    """Options controlling the path search."""

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer or None")
        if preferred_lines is None:
            preferred = []
        elif isinstance(preferred_lines, str):
            preferred = [preferred_lines]
        else:
            preferred = list(preferred_lines)
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = preferred

    def __repr__(self) -> str:
        return (f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
                f"preferred_lines={self.preferred_lines!r})")


class MinPQ:
    """Binary-heap min priority queue (ties are broken by insertion order)."""

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, priority, item):
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self):
        """Remove and return ``(priority, item)`` with the smallest priority."""
        if not self._heap:
            raise IndexError("priority queue underflow")
        priority, _, item = heapq.heappop(self._heap)
        return priority, item

    def is_empty(self) -> bool:
        return not self._heap

    def size(self) -> int:
        return len(self._heap)

    def __len__(self) -> int:
        return len(self._heap)


class _SearchState:
    """A labelled search state reached through ``edge`` from ``previous``."""

    __slots__ = ("node", "line", "transfers", "distance", "penalty", "cost", "previous", "edge")

    def __init__(self, node, line, transfers, distance, penalty, cost, previous, edge):
        self.node = node
        self.line = line
        self.transfers = transfers
        self.distance = distance
        self.penalty = penalty
        self.cost = cost
        self.previous = previous
        self.edge = edge


class ShortestPath:
    """Single-source shortest paths from ``source`` (a station number).

    Attributes:
        dist_to: station number -> distance (meters) of the best route found
                 for the configured mode. Only reachable stations are present.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_number(source):
            raise KeyError(f"unknown source station number {source}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._states = {}   # state key -> _SearchState
        self._best = {}     # station number -> key of its best settled state
        self._run()

    # ----- cost model ---------------------------------------------------------
    def _cost(self, distance, transfers, penalty):
        mode = self.config.mode
        if mode == "least_transfer":
            return (transfers, distance, penalty)
        if mode == "comprehensive":
            return (calculate_estimated_time(distance, transfers), penalty)
        return (distance, penalty)  # shortest_distance

    # ----- Dijkstra -----------------------------------------------------------
    def _run(self):
        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        start_key = (self.source, None, 0)
        start_state = _SearchState(self.source, None, 0, 0.0, 0, self._cost(0.0, 0, 0), None, None)
        self._states[start_key] = start_state

        queue = MinPQ()
        queue.insert(start_state.cost, start_key)
        settled = set()

        while not queue.is_empty():
            _, key = queue.del_min()
            if key in settled:
                continue
            settled.add(key)
            state = self._states[key]

            if state.node not in self._best:
                self._best[state.node] = key
                self.dist_to[state.node] = state.distance

            for edge in self.graph.neighbors(state.node):
                transfers = state.transfers
                if state.line is not None and edge.line != state.line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue
                distance = state.distance + edge.distance
                penalty = state.penalty
                if preferred and edge.line not in preferred:
                    penalty += 1
                next_key = (edge.dest, edge.line, transfers)
                if next_key in settled:
                    continue
                cost = self._cost(distance, transfers, penalty)
                existing = self._states.get(next_key)
                if existing is not None and not (cost < existing.cost):
                    continue
                self._states[next_key] = _SearchState(
                    edge.dest, edge.line, transfers, distance, penalty, cost, key, edge)
                queue.insert(cost, next_key)

    # ----- results ------------------------------------------------------------
    def has_path(self, target) -> bool:
        """True if ``target`` is reachable under the configured constraints."""
        return target in self._best

    def get_transfer_count(self, target) -> int:
        """Number of line changes on the best route to ``target`` (0 if unreachable)."""
        key = self._best.get(target)
        if key is None:
            return 0
        return self._states[key].transfers

    def path_with_edges(self, target):
        """Return ``(stations, edges)`` for the best route to ``target``.

        ``stations`` is the list of station numbers from source to target and
        ``edges`` the list of traversed edges. Both are empty if unreachable.
        The path is produced by backtracking through predecessor links.
        """
        key = self._best.get(target)
        if key is None:
            return [], []
        state = self._states[key]
        nodes = [state.node]
        edges = []
        while state.previous is not None:
            edges.append(state.edge)
            state = self._states[state.previous]
            nodes.append(state.node)
        nodes.reverse()
        edges.reverse()
        return nodes, edges
