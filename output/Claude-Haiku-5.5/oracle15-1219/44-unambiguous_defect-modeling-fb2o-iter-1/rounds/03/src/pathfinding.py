"""Shortest-path computation for the subway graph.

The module implements:
    * ``MinPQ``: a binary min-heap used as Dijkstra's priority queue.
    * ``PathfindingConfig``: query settings (mode, transfer limit, line preference).
    * ``ShortestPath``: Dijkstra's algorithm over (station, line, transfers) states,
      which allows exact transfer counting and transfer-limit enforcement.

The default mode is ``shortest_distance``, which returns the route with the
minimum total distance in meters.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, Tuple

from models import Edge, Graph, normalize_line

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES: Tuple[str, ...] = (
    MODE_SHORTEST_DISTANCE,
    MODE_LEAST_TRANSFER,
    MODE_COMPREHENSIVE,
)

# Cost added per line change in comprehensive mode.
TRANSFER_PENALTY_METERS: float = 1000.0
# Soft penalty per edge on a line that is not in the user's preference list.
NON_PREFERRED_LINE_PENALTY_METERS: float = 500.0

State = Tuple[str, Optional[str], int]
Label = Tuple[tuple, float, int, float]


class PathNotFoundError(Exception):
    """Raised when no route satisfies the requested constraints."""


class PathfindingConfig:
    """Settings controlling how a route is searched.

    Attributes:
        mode: One of ``shortest_distance`` (default), ``least_transfer``,
            ``comprehensive``.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: Canonical names of preferred lines (may be empty).
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[List[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(
                f"Unknown mode '{mode}', expected one of: {', '.join(VALID_MODES)}"
            )
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = [
            normalize_line(line) for line in (preferred_lines or []) if str(line).strip()
        ]


class MinPQ:
    """Binary min-heap priority queue.

    Items are stored with a priority; ``del_min`` returns the item with the
    smallest priority. Ties are broken by insertion order.
    """

    def __init__(self) -> None:
        self._keys: List[Tuple[Any, int]] = []
        self._items: List[Any] = []
        self._seq: int = 0

    @property
    def size(self) -> int:
        """Number of items currently in the queue."""
        return len(self._items)

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._items

    def insert(self, item: Any, priority: Any) -> None:
        """Insert ``item`` with the given ``priority``."""
        self._keys.append((priority, self._seq))
        self._seq += 1
        self._items.append(item)
        self._swim(len(self._items) - 1)

    def min_item(self) -> Any:
        """Return the minimum item without removing it."""
        if not self._items:
            raise IndexError("priority queue is empty")
        return self._items[0]

    def del_min(self) -> Tuple[Any, Any]:
        """Remove and return ``(item, priority)`` with the smallest priority."""
        if not self._items:
            raise IndexError("priority queue is empty")
        top_item = self._items[0]
        top_priority = self._keys[0][0]
        last = len(self._items) - 1
        self._swap(0, last)
        self._items.pop()
        self._keys.pop()
        if self._items:
            self._sink(0)
        return top_item, top_priority

    def _greater(self, i: int, j: int) -> bool:
        return self._keys[i] > self._keys[j]

    def _swap(self, i: int, j: int) -> None:
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._items[i], self._items[j] = self._items[j], self._items[i]

    def _swim(self, k: int) -> None:
        while k > 0:
            parent = (k - 1) // 2
            if not self._greater(parent, k):
                break
            self._swap(parent, k)
            k = parent

    def _sink(self, k: int) -> None:
        n = len(self._items)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._greater(child, child + 1):
                child += 1
            if not self._greater(k, child):
                break
            self._swap(k, child)
            k = child


class ShortestPath:
    """Dijkstra-based route finder over a subway ``Graph``.

    Args:
        graph: The subway network graph.
        source: Station number of the starting station.
        config: Search settings. Defaults to ``PathfindingConfig()``.
        distance_limit: Optional upper bound in meters on the travelled distance
            of any route considered. Routes longer than this are ignored.

    Attributes:
        dist_to: Actual travelled distance in meters to each reachable station.
    """

    def __init__(
        self,
        graph: Graph,
        source: str,
        config: Optional[PathfindingConfig] = None,
        distance_limit: Optional[float] = None,
    ) -> None:
        if not graph.has_node(source):
            raise ValueError(f"Source station {source!r} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.distance_limit = distance_limit
        self.dist_to: Dict[str, float] = {}
        self._transfers_to: Dict[str, int] = {}
        self._best_state: Dict[str, State] = {}
        self._prev: Dict[State, Tuple[State, Edge]] = {}
        self._preferred: Set[str] = set(self.config.preferred_lines)
        self._run()

    def _cost(self, transfers: int, distance: float, penalty: float) -> tuple:
        """Build the comparable search cost according to the query mode."""
        mode = self.config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            return (distance + penalty,)
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, distance + penalty)
        return (distance + penalty + TRANSFER_PENALTY_METERS * transfers,)

    def _preference_penalty(self, edge: Edge) -> float:
        """Return the soft penalty for using ``edge`` given the line preference."""
        if not self._preferred:
            return 0.0
        if normalize_line(edge.line) in self._preferred:
            return 0.0
        return NON_PREFERRED_LINE_PENALTY_METERS

    def _run(self) -> None:
        """Execute Dijkstra's algorithm and record the best label for every station."""
        max_transfers = self.config.max_transfers
        # Transfer counts are part of the search state only when they influence
        # the result (transfer-aware modes or an explicit transfer limit).
        track = self.config.mode != MODE_SHORTEST_DISTANCE or max_transfers is not None

        start: State = (self.source, None, 0)
        labels: Dict[State, Label] = {
            start: (self._cost(0, 0.0, 0.0), 0.0, 0, 0.0)
        }
        queue = MinPQ()
        queue.insert(start, labels[start][0])
        settled: Set[State] = set()

        while not queue.is_empty():
            state, _ = queue.del_min()
            if state in settled:
                continue
            settled.add(state)
            node, line, _ = state
            _, dist, transfers, pen = labels[state]

            for edge in self.graph.adjacent(node):
                nxt = edge.other(node)
                if nxt == node:
                    continue
                changed = line is not None and line != edge.line
                new_transfers = transfers + (1 if changed else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                new_dist = dist + edge.weight
                if self.distance_limit is not None and new_dist > self.distance_limit:
                    continue
                new_pen = pen + self._preference_penalty(edge)
                new_cost = self._cost(new_transfers, new_dist, new_pen)
                next_state: State = (nxt, edge.line, new_transfers if track else 0)
                if next_state in settled:
                    continue
                current = labels.get(next_state)
                if current is None or new_cost < current[0]:
                    labels[next_state] = (new_cost, new_dist, new_transfers, new_pen)
                    self._prev[next_state] = (state, edge)
                    queue.insert(next_state, new_cost)

        # Choose the cheapest label for every station (across lines/transfer counts).
        for state, (cost, _, _, _) in labels.items():
            node = state[0]
            incumbent = self._best_state.get(node)
            if incumbent is None or cost < labels[incumbent][0]:
                self._best_state[node] = state

        for node, state in self._best_state.items():
            _, dist, transfers, _ = labels[state]
            self.dist_to[node] = dist
            self._transfers_to[node] = transfers

    def has_path_to(self, target: str) -> bool:
        """Return True if ``target`` is reachable under the current constraints."""
        return target in self._best_state

    def path_with_edges(self, target: str) -> Tuple[List[str], List[Edge]]:
        """Return the station numbers and edges of the best route to ``target``.

        Raises:
            PathNotFoundError: If the target cannot be reached.
        """
        if target not in self._best_state:
            if self.config.max_transfers is not None:
                raise PathNotFoundError(
                    f"No route found within {self.config.max_transfers} transfer(s)"
                )
            raise PathNotFoundError("No route found between the stations")

        chain: List[State] = []
        current = self._best_state[target]
        while True:
            chain.append(current)
            if current not in self._prev:
                break
            current = self._prev[current][0]
        chain.reverse()

        nodes = [state[0] for state in chain]
        edges = [self._prev[state][1] for state in chain[1:]]
        return nodes, edges

    def get_transfer_count(self, target: str) -> int:
        """Return the number of line changes on the best route to ``target``.

        Raises:
            PathNotFoundError: If the target cannot be reached.
        """
        if target not in self._transfers_to:
            raise PathNotFoundError("No route found between the stations")
        return self._transfers_to[target]
