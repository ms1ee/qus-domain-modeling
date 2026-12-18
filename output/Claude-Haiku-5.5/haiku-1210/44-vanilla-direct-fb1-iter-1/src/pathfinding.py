"""Path search over the subway graph.

Implements:

* :class:`MinPQ` - a binary min-heap priority queue (O(log n) insert/delete-min);
* :class:`PathfindingConfig` - query settings (mode, transfer limit, line preference);
* :class:`ShortestPath` - Dijkstra's algorithm with path backtracking.

Dijkstra's algorithm runs on an expanded state space ``(station, line, transfers)``
so that transfers between lines can be counted, limited and optimized. Each
state is reached through one edge; a change of line between consecutive edges
at a station is a transfer. The complexity is O((V+E) log V) for each fixed
transfer bound.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, Tuple

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Transfer limit applied when the user does not configure one.
DEFAULT_TRANSFER_LIMIT = 10
# Equivalent distance of one transfer in the comprehensive score
# (about 5 minutes at 1.5 minutes per kilometer).
TRANSFER_PENALTY_METERS = 3333
# Penalty added for every edge that is not on a preferred line.
LINE_PREFERENCE_PENALTY_METERS = 1000


class MinPQ:
    """Binary min-heap priority queue.

    Keys must be mutually comparable (tuples of numbers are used by
    :class:`ShortestPath`). Items with equal keys are returned in heap order.
    """

    def __init__(self) -> None:
        self._keys: List[Any] = []
        self._items: List[Any] = []

    def __len__(self) -> int:
        return len(self._keys)

    def is_empty(self) -> bool:
        """Return True if the queue holds no elements."""
        return not self._keys

    def size(self) -> int:
        """Number of elements in the queue."""
        return len(self._keys)

    def min_key(self) -> Any:
        """Return the smallest key without removing it."""
        if not self._keys:
            raise IndexError("min_key() called on an empty priority queue")
        return self._keys[0]

    def insert(self, key: Any, item: Any) -> None:
        """Insert an item with the given priority key."""
        self._keys.append(key)
        self._items.append(item)
        self._swim(len(self._keys) - 1)

    def del_min(self) -> Tuple[Any, Any]:
        """Remove and return ``(key, item)`` with the smallest key."""
        if not self._keys:
            raise IndexError("del_min() called on an empty priority queue")
        key, item = self._keys[0], self._items[0]
        last = len(self._keys) - 1
        self._swap(0, last)
        self._keys.pop()
        self._items.pop()
        if self._keys:
            self._sink(0)
        return key, item

    def _swap(self, i: int, j: int) -> None:
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._items[i], self._items[j] = self._items[j], self._items[i]

    def _swim(self, k: int) -> None:
        while k > 0:
            parent = (k - 1) // 2
            if self._keys[k] < self._keys[parent]:
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sink(self, k: int) -> None:
        n = len(self._keys)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._keys[child + 1] < self._keys[child]:
                child += 1
            if self._keys[child] < self._keys[k]:
                self._swap(k, child)
                k = child
            else:
                break


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: Lines preferred by the passenger. Edges on other lines
            receive a soft penalty; an empty list disables the preference.
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[List[str]] = None,
    ) -> None:
        if mode not in MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {MODES}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines or [])

    def effective_transfer_limit(self) -> int:
        """Transfer bound used by the search."""
        if self.max_transfers is None:
            return DEFAULT_TRANSFER_LIMIT
        return self.max_transfers


# A search state: (station number, line the passenger is currently on, transfers so far)
_State = Tuple[int, Optional[str], int]


class _Record:
    """Best known information about a search state."""

    __slots__ = ("distance", "transfers", "penalty", "score", "prev", "edge")

    def __init__(
        self,
        distance: int,
        transfers: int,
        penalty: int,
        score: Tuple[Any, ...],
        prev: Optional[_State],
        edge: Optional[Edge],
    ) -> None:
        self.distance = distance
        self.transfers = transfers
        self.penalty = penalty
        self.score = score
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Single-source optimal path computation using Dijkstra's algorithm.

    Attributes:
        dist_to: Mapping from station number to the actual travel distance (m)
            of the optimal path from the source, for every reachable station.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_node(source):
            raise ValueError(f"Source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to: Dict[int, int] = {}
        self._best_state: Dict[int, _State] = {}
        self._records: Dict[_State, _Record] = {}
        self._run()

    def _score(self, distance: int, transfers: int, penalty: int) -> Tuple[Any, ...]:
        """Cost used to compare paths according to the query mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, distance + penalty)
        if mode == MODE_COMPREHENSIVE:
            return (distance + penalty + TRANSFER_PENALTY_METERS * transfers, 0)
        return (distance + penalty, 0)

    def _run(self) -> None:
        limit = self.config.effective_transfer_limit()
        preferred: Set[str] = set(self.config.preferred_lines)

        start: _State = (self.source, None, 0)
        start_record = _Record(0, 0, 0, self._score(0, 0, 0), None, None)
        self._records[start] = start_record

        pq = MinPQ()
        pq.insert(start_record.score, start)
        settled: Set[_State] = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)

            record = self._records[state]
            node, line_in, transfers_in = state
            # The first settled state of a station is its optimal one.
            if node not in self._best_state:
                self._best_state[node] = state
                self.dist_to[node] = record.distance

            for edge in self.graph.adjacent(node):
                next_line = edge.line
                transfers = transfers_in
                if line_in is not None and next_line != line_in:
                    transfers += 1
                if transfers > limit:
                    continue

                penalty = record.penalty
                if preferred and next_line not in preferred:
                    penalty += LINE_PREFERENCE_PENALTY_METERS
                distance = record.distance + edge.weight

                next_state: _State = (edge.dest, next_line, transfers)
                if next_state in settled:
                    continue
                next_score = self._score(distance, transfers, penalty)
                old = self._records.get(next_state)
                if old is None or next_score < old.score:
                    self._records[next_state] = _Record(
                        distance, transfers, penalty, next_score, state, edge
                    )
                    pq.insert(next_score, next_state)

    # ------------------------------------------------------------------
    # Public query API
    # ------------------------------------------------------------------
    def has_path_to(self, target: int) -> bool:
        """Return True if ``target`` is reachable within the transfer limit."""
        return target in self._best_state

    def distance_to(self, target: int) -> int:
        """Travel distance (meters) of the optimal path to ``target``.

        Raises:
            KeyError: If the target is unreachable.
        """
        return self.dist_to[target]

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return the station sequence and the edges of the optimal path.

        The station list starts with the source and ends with ``target``; the
        edge list has one element fewer. If the target is unreachable, both
        lists are empty.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        nodes: List[int] = []
        edges: List[Edge] = []
        while True:
            nodes.append(state[0])
            record = self._records[state]
            if record.prev is None:
                break
            edges.append(record.edge)  # type: ignore[arg-type]
            state = record.prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: int) -> int:
        """Number of line transfers on the optimal path to ``target`` (0 if unreachable)."""
        if target not in self._best_state:
            return 0
        return self._best_state[target][2]
