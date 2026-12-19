"""Path calculation: priority queue, Dijkstra shortest path and route building.

Dijkstra is run over labelled states ``(station number, line, transfers)``
so that line changes (transfers) can be counted, limited and optimised.
Costs are tuples so that the same engine supports the three query modes:

  * ``shortest_distance`` : minimise total distance (meters)
  * ``least_transfer``    : minimise transfers, then distance
  * ``comprehensive``     : distance plus a penalty per transfer

A ``line_preference`` adds a small penalty to edges that are not on the
preferred lines; the physical distance reported is unaffected.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Set, Tuple

from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge, Graph, Route, clean_name, normalize_line

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")

PREFERENCE_PENALTY_M = 300.0   # extra cost for edges off the preferred lines
TRANSFER_PENALTY_M = 500.0     # extra cost per transfer in comprehensive mode
DEFAULT_TRANSFER_CAP = 10      # transfer limit used when none is configured


class PathNotFoundError(Exception):
    """Raised when no route satisfies the constraints of a query."""


class PathfindingConfig:
    """Configuration of a path query."""

    def __init__(
        self,
        mode: str = "shortest_distance",
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[List[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"unsupported mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = [
            clean_name(line) for line in (preferred_lines or []) if clean_name(line)
        ]


class MinPQ:
    """Binary min-heap priority queue.

    Items are stored as ``(key, sequence, item)`` so keys may be compared
    safely even when items are not comparable. Duplicate insertions are
    allowed (lazy deletion is performed by the caller), which keeps the
    implementation simple while preserving O(log n) operations.
    """

    def __init__(self) -> None:
        self.heap: List[tuple] = []
        self._seq = 0

    @property
    def size(self) -> int:
        return len(self.heap)

    def is_empty(self) -> bool:
        return not self.heap

    def min_key(self):
        if not self.heap:
            raise IndexError("priority queue is empty")
        return self.heap[0][0]

    def insert(self, key, item) -> None:
        self.heap.append((key, self._seq, item))
        self._seq += 1
        self._swim(len(self.heap) - 1)

    def del_min(self):
        """Remove and return ``(key, item)`` with the smallest key."""
        if not self.heap:
            raise IndexError("priority queue underflow")
        top = self.heap[0]
        last = self.heap.pop()
        if self.heap:
            self.heap[0] = last
            self._sink(0)
        return top[0], top[2]

    def _less(self, i: int, j: int) -> bool:
        return self.heap[i][:2] < self.heap[j][:2]

    def _swap(self, i: int, j: int) -> None:
        self.heap[i], self.heap[j] = self.heap[j], self.heap[i]

    def _swim(self, k: int) -> None:
        while k > 0:
            parent = (k - 1) // 2
            if self._less(k, parent):
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sink(self, k: int) -> None:
        n = len(self.heap)
        while True:
            left = 2 * k + 1
            if left >= n:
                break
            child = left
            right = left + 1
            if right < n and self._less(right, left):
                child = right
            if self._less(child, k):
                self._swap(child, k)
                k = child
            else:
                break


State = Tuple[int, Optional[str], int]  # (station number, arrival line, transfers)


class ShortestPath:
    """Dijkstra shortest path computation from a source station.

    After construction the following are available:
      * ``dist_to``: physical distance (meters) of the best route to each station
      * ``path_with_edges(target)``: station numbers and edges of that route
      * ``get_transfer_count(target)``: number of transfers on that route
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if source not in graph.number_to_station:
            raise KeyError(f"unknown source station number {source}")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.algorithm = "Dijkstra"
        self.mode = self.config.mode
        self.dist_to: Dict[int, float] = {}
        self.transfers_to: Dict[int, int] = {}

        self._cap = (
            self.config.max_transfers
            if self.config.max_transfers is not None
            else DEFAULT_TRANSFER_CAP
        )
        self._cost: Dict[State, tuple] = {}
        self._wdist: Dict[State, float] = {}      # weighted distance incl. penalties
        self._distance: Dict[State, float] = {}   # physical distance
        self._prev: Dict[State, Tuple[State, Edge]] = {}
        self._best_state: Dict[int, State] = {}
        self._run()

    # ------------------------------------------------------------------ #
    # Cost model
    # ------------------------------------------------------------------ #
    def _key(self, weighted_distance: float, transfers: int) -> tuple:
        """Return the comparable cost of a label for the configured mode."""
        if self.mode == "least_transfer":
            return (float(transfers), weighted_distance)
        if self.mode == "comprehensive":
            return (weighted_distance + TRANSFER_PENALTY_M * transfers,)
        return (weighted_distance,)

    # ------------------------------------------------------------------ #
    # Dijkstra
    # ------------------------------------------------------------------ #
    def _run(self) -> None:
        preferred: Set[str] = {normalize_line(line) for line in self.config.preferred_lines}

        start: State = (self.source, None, 0)
        self._wdist[start] = 0.0
        self._distance[start] = 0.0
        self._cost[start] = self._key(0.0, 0)

        pq = MinPQ()
        pq.insert(self._cost[start], start)

        while not pq.is_empty():
            key, state = pq.del_min()
            if key != self._cost[state]:
                continue  # stale queue entry
            node, line, transfers = state

            for edge in self.graph.neighbors(node):
                new_transfers = transfers + (1 if line is not None and edge.line != line else 0)
                if new_transfers > self._cap:
                    continue

                penalty = 0.0
                if preferred and normalize_line(edge.line) not in preferred:
                    penalty = PREFERENCE_PENALTY_M

                new_wdist = self._wdist[state] + edge.distance + penalty
                new_state: State = (edge.dest, edge.line, new_transfers)
                new_key = self._key(new_wdist, new_transfers)
                old_key = self._cost.get(new_state)
                if old_key is None or new_key < old_key:
                    self._cost[new_state] = new_key
                    self._wdist[new_state] = new_wdist
                    self._distance[new_state] = self._distance[state] + edge.distance
                    self._prev[new_state] = (state, edge)
                    pq.insert(new_key, new_state)

        # Choose the best label for every station.
        for state, key in self._cost.items():
            node = state[0]
            current = self._best_state.get(node)
            if current is None or key < self._cost[current]:
                self._best_state[node] = state

        for node, state in self._best_state.items():
            self.dist_to[node] = self._distance[state]
            self.transfers_to[node] = state[2]

    # ------------------------------------------------------------------ #
    # Queries
    # ------------------------------------------------------------------ #
    def has_path(self, target: int) -> bool:
        """Return True if ``target`` is reachable under the configured constraints."""
        return target in self._best_state

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return ``(station numbers, edges)`` from the source to ``target``.

        Returns ``([], [])`` when the target is unreachable.
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []
        nodes = [state[0]]
        edges: List[Edge] = []
        while state in self._prev:
            prev_state, edge = self._prev[state]
            edges.append(edge)
            nodes.append(prev_state[0])
            state = prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the route to ``target`` (0 if unreachable)."""
        return self.transfers_to.get(target, 0)


def find_route(
    graph: Graph,
    start_name: str,
    end_name: str,
    config: Optional[PathfindingConfig] = None,
) -> Route:
    """Compute the best route between two stations and return a ``Route``.

    Raises ValueError for invalid station names and PathNotFoundError when
    no route satisfies the configuration (for example the transfer limit).
    """
    config = config or PathfindingConfig()
    start_name = clean_name(start_name)
    end_name = clean_name(end_name)

    if not graph.has_station(start_name):
        raise ValueError(f"Starting station '{start_name}' does not exist")
    if not graph.has_station(end_name):
        raise ValueError(f"Ending station '{end_name}' does not exist")
    if start_name == end_name:
        raise ValueError("Starting station cannot be the same as the ending station")

    source = graph.get_number(start_name)
    target = graph.get_number(end_name)
    sp = ShortestPath(graph, source, config)
    if not sp.has_path(target):
        raise PathNotFoundError(
            f"No route found from '{start_name}' to '{end_name}' with the given constraints"
        )

    node_ids, edges = sp.path_with_edges(target)
    names = [graph.get_name(node) for node in node_ids]
    distance = float(sum(edge.distance for edge in edges))
    transfers = sp.get_transfer_count(target)

    if config.max_transfers is not None and transfers > config.max_transfers:
        raise PathNotFoundError(
            f"No route found within {config.max_transfers} transfer(s)"
        )

    fare = Sum_money(distance)
    estimated_time = calculate_estimated_time(distance, transfers)
    return Route(
        station_names=names,
        edges=edges,
        total_distance=distance,
        transfer_count=transfers,
        estimated_time=estimated_time,
        fare=fare,
    )
