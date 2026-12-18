"""Shortest path computation for the Beijing Subway network.

The module implements:
    * ``MinPQ``: a binary min-heap used as Dijkstra's priority queue.
    * ``PathfindingConfig``: query options (mode, transfer limit, line preference).
    * ``ShortestPath``: Dijkstra's algorithm over (station, arrival line) states.

Transfers are detected when consecutive edges belong to different lines. Since
a transfer station is a single graph vertex shared by several lines, the
search state includes the line used to arrive at a station, which allows the
algorithm to correctly account for transfers at multi-line interchanges.
"""

from typing import Dict, List, Optional, Set, Tuple

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance (meters) charged per transfer in comprehensive mode.
TRANSFER_PENALTY_M = 1000
# Equivalent distance (meters) charged per edge on a non-preferred line.
PREFERENCE_PENALTY_M = 300

# A search state is (station number, line used to arrive); None at the source.
State = Tuple[int, Optional[str]]


class NoPathError(Exception):
    """Raised when no route satisfies the query constraints."""


class MinPQ:
    """Binary min-heap priority queue keyed by comparable keys.

    Insertion and removal of the minimum run in O(log n). Dijkstra's algorithm
    uses lazy deletion (duplicate entries are skipped when popped), which keeps
    the overall complexity at O((V+E) log V).
    """

    def __init__(self) -> None:
        self._keys: List = []
        self._items: List = []

    def is_empty(self) -> bool:
        """Return True if the queue holds no elements."""
        return not self._keys

    def size(self) -> int:
        """Return the number of elements in the queue."""
        return len(self._keys)

    def min_key(self):
        """Return the smallest key without removing it.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._keys:
            raise IndexError("min_key() called on an empty MinPQ")
        return self._keys[0]

    def insert(self, key, item) -> None:
        """Insert an item with the given priority key."""
        self._keys.append(key)
        self._items.append(item)
        self._swim(len(self._keys) - 1)

    def del_min(self):
        """Remove and return the (key, item) pair with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._keys:
            raise IndexError("del_min() called on an empty MinPQ")
        top_key, top_item = self._keys[0], self._items[0]
        last = len(self._keys) - 1
        self._swap(0, last)
        self._keys.pop()
        self._items.pop()
        if self._keys:
            self._sink(0)
        return top_key, top_item

    def _swap(self, i: int, j: int) -> None:
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._items[i], self._items[j] = self._items[j], self._items[i]

    def _swim(self, index: int) -> None:
        """Move the element at index up until heap order is restored."""
        while index > 0:
            parent = (index - 1) // 2
            if self._keys[index] < self._keys[parent]:
                self._swap(index, parent)
                index = parent
            else:
                break

    def _sink(self, index: int) -> None:
        """Move the element at index down until heap order is restored."""
        size = len(self._keys)
        while True:
            left = 2 * index + 1
            if left >= size:
                break
            child = left
            right = left + 1
            if right < size and self._keys[right] < self._keys[left]:
                child = right
            if self._keys[child] < self._keys[index]:
                self._swap(index, child)
                index = child
            else:
                break


class PathfindingConfig:
    """Options that control how a route is searched.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum allowed transfers, or None for unlimited.
        preferred_lines: Lines that are preferred; empty list means no preference.
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[List[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode '{mode}'. Valid modes: {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines) if preferred_lines else []

    def is_preferred(self, line: str) -> bool:
        """Return True if the line is acceptable under the preference setting."""
        return not self.preferred_lines or line in self.preferred_lines


class ShortestPath:
    """Dijkstra-based route search from a single source station.

    The search runs once in the constructor. Afterwards the results are
    queried with ``dist_to``, ``path_with_edges`` and ``get_transfer_count``.

    Attributes:
        dist_to: Mapping station number -> total distance in meters of the
            selected route to that station (reachable stations only).
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_vertex(source):
            raise ValueError(f"Source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()

        self.dist_to: Dict[int, int] = {}
        self._transfers_to: Dict[int, int] = {}
        self._best_state: Dict[int, State] = {}
        self._labels: Dict[State, Tuple[int, int, int]] = {}
        self._costs: Dict[State, tuple] = {}
        self._pred: Dict[State, Optional[Tuple[State, Edge]]] = {}
        self._run()

    # ----- cost model --------------------------------------------------------
    def _cost(self, distance: int, transfers: int, nonpreferred: int) -> tuple:
        """Build the comparable cost tuple for the configured mode.

        Lower tuples are better. Tuples are compared lexicographically.
        """
        mode = self.config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            return (distance, transfers, nonpreferred)
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, distance, nonpreferred)
        # Comprehensive: weighted combination of distance, transfers and preference.
        score = distance + TRANSFER_PENALTY_M * transfers + PREFERENCE_PENALTY_M * nonpreferred
        return (score, distance, transfers)

    # ----- search ------------------------------------------------------------
    def _run(self) -> None:
        """Execute Dijkstra's algorithm over (station, line) states."""
        max_transfers = self.config.max_transfers
        start: State = (self.source, None)
        labels = self._labels
        costs = self._costs
        pred = self._pred

        labels[start] = (0, 0, 0)
        costs[start] = self._cost(0, 0, 0)
        pred[start] = None

        done: Set[State] = set()
        pq = MinPQ()
        pq.insert(costs[start], start)

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in done:
                continue  # stale entry (lazy deletion)
            done.add(state)

            node, line = state
            dist, transfers, nonpreferred = labels[state]

            for edge in self.graph.neighbors(node):
                new_transfers = transfers
                if line is not None and edge.line != line:
                    new_transfers += 1
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                new_nonpreferred = nonpreferred
                if not self.config.is_preferred(edge.line):
                    new_nonpreferred += 1

                new_distance = dist + edge.distance
                new_state: State = (edge.dest, edge.line)
                if new_state in done:
                    continue
                new_cost = self._cost(new_distance, new_transfers, new_nonpreferred)
                old_cost = costs.get(new_state)
                if old_cost is None or new_cost < old_cost:
                    costs[new_state] = new_cost
                    labels[new_state] = (new_distance, new_transfers, new_nonpreferred)
                    pred[new_state] = (state, edge)
                    pq.insert(new_cost, new_state)

        # Choose the best arrival state for every reached station.
        best_cost: Dict[int, tuple] = {}
        for state, cost in costs.items():
            node = state[0]
            if node not in best_cost or cost < best_cost[node]:
                best_cost[node] = cost
                self._best_state[node] = state

        for node, state in self._best_state.items():
            distance, transfers, _ = labels[state]
            self.dist_to[node] = distance
            self._transfers_to[node] = transfers

    # ----- queries -----------------------------------------------------------
    def has_path(self, target: int) -> bool:
        """Return True if the target station is reachable under the constraints."""
        return target in self._best_state

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return the station sequence and the edges of the route to target.

        Returns:
            A tuple ``(stations, edges)`` where ``stations`` starts at the source
            and ends at target, and ``edges[i]`` joins ``stations[i]`` and
            ``stations[i + 1]``.

        Raises:
            NoPathError: If the target cannot be reached under the constraints.
        """
        if not self.has_path(target):
            raise NoPathError(f"No route found to station {target}")

        state: Optional[State] = self._best_state[target]
        states: List[State] = []
        edges: List[Edge] = []
        while state is not None:
            states.append(state)
            link = self._pred[state]
            if link is None:
                break
            previous, edge = link
            edges.append(edge)
            state = previous
        states.reverse()
        edges.reverse()

        stations: List[int] = []
        for node, _ in states:
            if not stations or stations[-1] != node:
                stations.append(node)
        return stations, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the route to target.

        Raises:
            NoPathError: If the target cannot be reached under the constraints.
        """
        if not self.has_path(target):
            raise NoPathError(f"No route found to station {target}")
        return self._transfers_to[target]
