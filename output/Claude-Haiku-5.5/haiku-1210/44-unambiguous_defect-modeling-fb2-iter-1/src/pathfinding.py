"""Shortest path computation based on Dijkstra's algorithm with a binary-heap priority queue.

The search runs over states (station number, line used to arrive). This makes
transfer counting possible: switching from one line to another at a station
counts as one transfer. Edge costs are additive, so the Dijkstra invariant holds
for every supported mode:

* ``shortest_distance``: cost = distance in meters.
* ``least_transfer``: cost = transfers * 1e9 + distance (lexicographic).
* ``comprehensive``: cost = distance + transfers * 1500 m.

A line preference adds a penalty to edges that are not on a preferred line.
A maximum transfer limit prunes any label exceeding that number of transfers.
"""

import math
import re
from typing import Dict, Hashable, List, Optional, Set, Tuple

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

TRANSFER_PENALTY_METERS = 1500.0
LEAST_TRANSFER_WEIGHT = 1e9
PREFERENCE_PENALTY_METERS = 2000.0

State = Tuple[int, Optional[str]]


def normalize_line_name(name: str) -> str:
    """Normalize a line name for case/whitespace-insensitive comparison."""
    return re.sub(r"\s+", " ", str(name)).strip().casefold()


class PathfindingConfig:
    """Configuration of a path search.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[object] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode '{mode}'. Valid modes: {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers cannot be negative")
        if preferred_lines is None:
            preferred: List[str] = []
        elif isinstance(preferred_lines, str):
            preferred = [preferred_lines.strip()] if preferred_lines.strip() else []
        else:
            preferred = [str(item).strip() for item in preferred_lines if str(item).strip()]
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = preferred

    def __repr__(self) -> str:
        return (
            f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
            f"preferred_lines={self.preferred_lines!r})"
        )


class MinPQ:
    """Indexed binary min-heap priority queue.

    Items are hashable and unique; each item carries a numeric key. The heap
    supports insert, del_min and decrease_key in O(log n).
    """

    def __init__(self) -> None:
        self._keys: List[float] = []
        self._items: List[Hashable] = []
        self._index: Dict[Hashable, int] = {}

    @property
    def size(self) -> int:
        """Number of items currently in the queue."""
        return len(self._items)

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._items

    def contains(self, item: Hashable) -> bool:
        """Return True if ``item`` is in the queue."""
        return item in self._index

    def key_of(self, item: Hashable) -> float:
        """Return the current key of ``item``."""
        return self._keys[self._index[item]]

    def insert(self, item: Hashable, key: float) -> None:
        """Insert a new item with the given key."""
        if item in self._index:
            raise ValueError("Item is already in the priority queue")
        self._items.append(item)
        self._keys.append(key)
        position = len(self._items) - 1
        self._index[item] = position
        self._swim(position)

    def decrease_key(self, item: Hashable, key: float) -> None:
        """Lower the key of an existing item."""
        position = self._index[item]
        if key > self._keys[position]:
            raise ValueError("New key is larger than the current key")
        self._keys[position] = key
        self._swim(position)

    def insert_or_decrease(self, item: Hashable, key: float) -> None:
        """Insert the item, or lower its key if it is already present with a larger key."""
        if item in self._index:
            position = self._index[item]
            if key < self._keys[position]:
                self._keys[position] = key
                self._swim(position)
        else:
            self.insert(item, key)

    def min_item(self) -> Hashable:
        """Return the item with the smallest key without removing it."""
        if not self._items:
            raise IndexError("MinPQ is empty")
        return self._items[0]

    def del_min(self) -> Hashable:
        """Remove and return the item with the smallest key."""
        if not self._items:
            raise IndexError("MinPQ is empty")
        top = self._items[0]
        last = len(self._items) - 1
        self._swap(0, last)
        self._items.pop()
        self._keys.pop()
        del self._index[top]
        if self._items:
            self._sink(0)
        return top

    def _swap(self, i: int, j: int) -> None:
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._items[i], self._items[j] = self._items[j], self._items[i]
        self._index[self._items[i]] = i
        self._index[self._items[j]] = j

    def _swim(self, k: int) -> None:
        while k > 0:
            parent = (k - 1) // 2
            if self._keys[k] < self._keys[parent]:
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sink(self, k: int) -> None:
        n = len(self._items)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._keys[child + 1] < self._keys[child]:
                child += 1
            if self._keys[k] <= self._keys[child]:
                break
            self._swap(k, child)
            k = child


class _Label:
    """Best known label for a search state."""

    __slots__ = ("key", "distance", "transfers", "prev", "edge")

    def __init__(
        self,
        key: float,
        distance: float,
        transfers: int,
        prev: Optional[State],
        edge: Optional[Edge],
    ) -> None:
        self.key = key
        self.distance = distance
        self.transfers = transfers
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Dijkstra-based route search from a source station.

    Attributes:
        dist_to: Mapping station number -> physical distance (meters) of the
            best route found to that station under the configured mode.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_vertex(source):
            raise ValueError(f"Source station number {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self._preferred: Set[str] = {normalize_line_name(name) for name in self.config.preferred_lines}
        self._labels: Dict[State, _Label] = {}
        self._best_state: Dict[int, State] = {}
        self.dist_to: Dict[int, float] = {}
        self._run()

    def _edge_cost(self, edge: Edge, transfer: int) -> float:
        """Return the additive cost of traversing ``edge`` under the current mode."""
        cost = edge.distance
        if self._preferred and normalize_line_name(edge.line) not in self._preferred:
            cost += PREFERENCE_PENALTY_METERS
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return transfer * LEAST_TRANSFER_WEIGHT + cost
        if mode == MODE_COMPREHENSIVE:
            return cost + transfer * TRANSFER_PENALTY_METERS
        return cost

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over (station, line) states."""
        start: State = (self.source, None)
        self._labels[start] = _Label(0.0, 0.0, 0, None, None)
        queue = MinPQ()
        queue.insert(start, 0.0)
        settled: Set[State] = set()
        max_transfers = self.config.max_transfers

        while not queue.is_empty():
            state = queue.del_min()
            settled.add(state)
            node, line = state
            label = self._labels[state]
            for edge in self.graph.adjacent_edges(node):
                nxt = edge.other(node)
                transfer = 1 if (line is not None and line != edge.line) else 0
                new_transfers = label.transfers + transfer
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                next_state: State = (nxt, edge.line)
                if next_state in settled:
                    continue
                new_key = label.key + self._edge_cost(edge, transfer)
                current = self._labels.get(next_state)
                if current is None or new_key < current.key:
                    self._labels[next_state] = _Label(
                        new_key,
                        label.distance + edge.distance,
                        new_transfers,
                        state,
                        edge,
                    )
                    queue.insert_or_decrease(next_state, new_key)

        for state, label in self._labels.items():
            node = state[0]
            best = self._best_state.get(node)
            if best is None or label.key < self._labels[best].key:
                self._best_state[node] = state
        for node, state in self._best_state.items():
            self.dist_to[node] = self._labels[state].distance

    def has_path_to(self, target: int) -> bool:
        """Return True if ``target`` is reachable under the configuration."""
        return target in self._best_state

    def distance_to(self, target: int) -> float:
        """Return the distance in meters to ``target`` (infinity if unreachable)."""
        return self.dist_to.get(target, math.inf)

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Backtrack the route to ``target``.

        Returns:
            A tuple (station numbers from source to target, edges in traversal
            order). Both are empty lists when the target is unreachable.
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []
        label = self._labels[state]
        nodes: List[int] = [target]
        edges: List[Edge] = []
        while label.prev is not None:
            edges.append(label.edge)  # type: ignore[arg-type]
            state = label.prev
            nodes.append(state[0])
            label = self._labels[state]
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the best route to ``target`` (0 if unreachable)."""
        state = self._best_state.get(target)
        if state is None:
            return 0
        return self._labels[state].transfers
