"""Shortest path computation.

Provides an indexed binary-heap priority queue (``MinPQ``) and a Dijkstra-based
``ShortestPath`` search. Because a passenger's transfers depend on the line
being ridden, the search runs over ``(station, line)`` states. Transfers are
modelled as zero-distance moves between the lines serving the same station.
"""

from __future__ import annotations

from typing import Any, Dict, Hashable, List, Optional, Tuple

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent extra cost (meters) charged for every transfer in comprehensive mode.
TRANSFER_PENALTY_METERS = 800.0
# Extra cost (meters) charged for every ride on a non-preferred line.
PREFERENCE_PENALTY_METERS = 300.0


class PathNotFoundError(ValueError):
    """Raised when no path exists to the requested station."""


class PathfindingConfig:
    """Configuration for a path search.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: Lines favoured by the search (may be empty).
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[List[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"unknown path mode {mode!r}; expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers cannot be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines or [])


class MinPQ:
    """Indexed min priority queue backed by a binary heap.

    Each item is unique. Keys can be lowered with ``decrease_key``. All
    operations run in O(log n) time.
    """

    def __init__(self) -> None:
        self.heap: List[List[Any]] = []  # entries are [key, item]
        self._index: Dict[Hashable, int] = {}  # item -> position in heap

    @property
    def size(self) -> int:
        """Number of items currently in the queue."""
        return len(self.heap)

    def is_empty(self) -> bool:
        """Return True when the queue holds no items."""
        return not self.heap

    def contains(self, item: Hashable) -> bool:
        """Return True if ``item`` is currently queued."""
        return item in self._index

    def insert(self, item: Hashable, key: Any) -> None:
        """Insert a new item with the given key."""
        if item in self._index:
            raise ValueError("item is already in the priority queue")
        self.heap.append([key, item])
        self._index[item] = len(self.heap) - 1
        self._swim(len(self.heap) - 1)

    def decrease_key(self, item: Hashable, key: Any) -> None:
        """Lower the key of an item already in the queue."""
        position = self._index.get(item)
        if position is None:
            raise KeyError("item is not in the priority queue")
        if key > self.heap[position][0]:
            raise ValueError("new key is larger than the current key")
        self.heap[position][0] = key
        self._swim(position)

    def min_item(self) -> Hashable:
        """Return the item with the smallest key without removing it."""
        if not self.heap:
            raise IndexError("priority queue is empty")
        return self.heap[0][1]

    def min_key(self) -> Any:
        """Return the smallest key without removing it."""
        if not self.heap:
            raise IndexError("priority queue is empty")
        return self.heap[0][0]

    def del_min(self) -> Tuple[Hashable, Any]:
        """Remove and return ``(item, key)`` with the smallest key."""
        if not self.heap:
            raise IndexError("priority queue is empty")
        top_key, top_item = self.heap[0]
        last = len(self.heap) - 1
        self._swap(0, last)
        self.heap.pop()
        del self._index[top_item]
        if self.heap:
            self._sink(0)
        return top_item, top_key

    def _swap(self, i: int, j: int) -> None:
        self.heap[i], self.heap[j] = self.heap[j], self.heap[i]
        self._index[self.heap[i][1]] = i
        self._index[self.heap[j][1]] = j

    def _swim(self, k: int) -> None:
        while k > 0:
            parent = (k - 1) // 2
            if self.heap[k][0] < self.heap[parent][0]:
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sink(self, k: int) -> None:
        n = len(self.heap)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self.heap[child + 1][0] < self.heap[child][0]:
                child += 1
            if self.heap[child][0] < self.heap[k][0]:
                self._swap(k, child)
                k = child
            else:
                break


class _StateInfo:
    """Best known information for a (station, line) search state."""

    __slots__ = ("key", "distance", "penalty", "transfers", "prev", "edge")

    def __init__(
        self,
        key: Tuple[Any, ...],
        distance: float,
        penalty: float,
        transfers: int,
        prev: Optional[Tuple[int, Optional[str]]],
        edge: Optional[Edge],
    ) -> None:
        self.key = key
        self.distance = distance
        self.penalty = penalty
        self.transfers = transfers
        self.prev = prev
        self.edge = edge


State = Tuple[int, Optional[str]]


class ShortestPath:
    """Dijkstra's shortest path computed from a source station.

    The search runs on ``(station, line)`` states using a priority queue, so
    the complexity is O((V+E) log V) for the state graph. The search is run
    once in the constructor.

    Attributes:
        graph: The graph searched.
        source: Source station number.
        config: The ``PathfindingConfig`` used.
        dist_to: Best distance in meters to each reachable station.
        edge_to: Last edge of the best path to each reachable station.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_vertex(source):
            raise ValueError(f"source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to: Dict[int, float] = {}
        self.edge_to: Dict[int, Edge] = {}
        self._states: Dict[State, _StateInfo] = {}
        self._node_best: Dict[int, State] = {}
        self._run()

    # ----- public query API --------------------------------------------------
    def has_path_to(self, target: int) -> bool:
        """Return True if ``target`` is reachable under the current configuration."""
        return target in self._node_best

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return the station numbers and edges of the best path to ``target``.

        Raises:
            PathNotFoundError: If the target is unreachable.
        """
        state = self._best_state(target)
        nodes: List[int] = []
        edges: List[Edge] = []
        current: Optional[State] = state
        while current is not None:
            info = self._states[current]
            nodes.append(current[0])
            if info.edge is not None:
                edges.append(info.edge)
            current = info.prev
        nodes.reverse()
        edges.reverse()

        stations: List[int] = []
        for node in nodes:
            if not stations or stations[-1] != node:
                stations.append(node)
        return stations, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line transfers on the best path to ``target``."""
        return self._states[self._best_state(target)].transfers

    def get_transfer_points(self, target: int) -> List[Tuple[int, str, str]]:
        """Return ``(station, from_line, to_line)`` for each transfer on the best path."""
        current: Optional[State] = self._best_state(target)
        points: List[Tuple[int, str, str]] = []
        while current is not None:
            info = self._states[current]
            if info.prev is None:
                break
            if info.edge is None:  # a transfer move keeps the station unchanged
                points.append((current[0], info.prev[1], current[1]))
            current = info.prev
        points.reverse()
        return points

    # ----- internals ---------------------------------------------------------
    def _best_state(self, target: int) -> State:
        state = self._node_best.get(target)
        if state is None:
            raise PathNotFoundError(f"no path from station {self.source} to station {target}")
        return state

    def _make_key(self, distance: float, penalty: float, transfers: int) -> Tuple[Any, ...]:
        """Build the priority key for a state according to the search mode."""
        cost = distance + penalty
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, cost)
        if mode == MODE_COMPREHENSIVE:
            return (cost + TRANSFER_PENALTY_METERS * transfers, transfers)
        return (cost, transfers)

    def _is_disfavoured(self, line: str) -> bool:
        preferred = self.config.preferred_lines
        return bool(preferred) and line not in preferred

    def _run(self) -> None:
        start: State = (self.source, None)
        self._states[start] = _StateInfo(self._make_key(0.0, 0.0, 0), 0.0, 0.0, 0, None, None)
        queue = MinPQ()
        queue.insert(start, self._states[start].key)
        done: set = set()

        while not queue.is_empty():
            state, _ = queue.del_min()
            if state in done:
                continue
            done.add(state)
            info = self._states[state]
            vertex, line = state

            # Ride an edge (on the current line, or any line when boarding).
            for edge in self.graph.adjacent(vertex):
                if line is not None and edge.line != line:
                    continue
                penalty = info.penalty + (PREFERENCE_PENALTY_METERS if self._is_disfavoured(edge.line) else 0.0)
                self._relax(
                    queue,
                    done,
                    state,
                    (edge.other(vertex), edge.line),
                    info.distance + edge.weight,
                    penalty,
                    info.transfers,
                    edge,
                )

            # Transfer to another line serving the same station.
            if line is not None:
                for other_line in self.graph.lines_at(vertex):
                    if other_line != line:
                        self._relax(
                            queue,
                            done,
                            state,
                            (vertex, other_line),
                            info.distance,
                            info.penalty,
                            info.transfers + 1,
                            None,
                        )

        self._summarise()

    def _relax(
        self,
        queue: MinPQ,
        done: set,
        prev: State,
        nxt: State,
        distance: float,
        penalty: float,
        transfers: int,
        edge: Optional[Edge],
    ) -> None:
        limit = self.config.max_transfers
        if limit is not None and transfers > limit:
            return
        if nxt in done:
            return
        key = self._make_key(distance, penalty, transfers)
        current = self._states.get(nxt)
        if current is None or key < current.key:
            self._states[nxt] = _StateInfo(key, distance, penalty, transfers, prev, edge)
            if queue.contains(nxt):
                queue.decrease_key(nxt, key)
            else:
                queue.insert(nxt, key)

    def _summarise(self) -> None:
        """Pick the best state for every station and publish dist_to / edge_to."""
        for state, info in self._states.items():
            node = state[0]
            best = self._node_best.get(node)
            if best is None or info.key < self._states[best].key:
                self._node_best[node] = state
        for node, state in self._node_best.items():
            info = self._states[state]
            self.dist_to[node] = info.distance
            if info.edge is not None:
                self.edge_to[node] = info.edge
