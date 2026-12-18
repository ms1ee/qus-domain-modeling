"""Shortest-path computation for the subway network.

Provides:
    * MinPQ: a binary-heap based min priority queue.
    * PathfindingConfig: query configuration (mode, transfer limit, line preference).
    * ShortestPath: Dijkstra's algorithm over (station, arriving line) states, so
      that transfers between lines can be counted and constrained.

Time complexity of the Dijkstra search is O((V+E) log V) for the shortest
distance mode, where V and E are measured over the state graph.
"""

from typing import Any, Dict, List, Optional, Set, Tuple

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Penalty (in meters-equivalent) added per transfer in comprehensive mode.
TRANSFER_PENALTY_METERS = 500.0
# Penalty (in meters-equivalent) added per edge that is not on a preferred line.
NON_PREFERRED_LINE_PENALTY_METERS = 300.0


class MinPQ:
    """Binary min-heap priority queue.

    Items are stored with a key; ``del_min`` returns the item with the smallest
    key. A monotonically increasing sequence number breaks ties so that items
    themselves never need to be comparable.
    """

    def __init__(self) -> None:
        # Each entry is [key, sequence_number, item].
        self._heap: List[List[Any]] = []
        self._counter = 0

    def __len__(self) -> int:
        return len(self._heap)

    def is_empty(self) -> bool:
        """Return True if the queue contains no items."""
        return not self._heap

    def insert(self, key: Any, item: Any) -> None:
        """Insert an item with the given priority key. O(log n)."""
        self._heap.append([key, self._counter, item])
        self._counter += 1
        self._swim(len(self._heap) - 1)

    def min_key(self) -> Any:
        """Return the smallest key without removing it. Raises IndexError if empty."""
        if self.is_empty():
            raise IndexError("min_key() called on an empty MinPQ")
        return self._heap[0][0]

    def del_min(self) -> Tuple[Any, Any]:
        """Remove and return the (key, item) pair with the smallest key. O(log n)."""
        if self.is_empty():
            raise IndexError("del_min() called on an empty MinPQ")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sink(0)
        return top[0], top[2]

    def _less(self, i: int, j: int) -> bool:
        a = self._heap[i]
        b = self._heap[j]
        return (a[0], a[1]) < (b[0], b[1])

    def _swap(self, i: int, j: int) -> None:
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]

    def _swim(self, k: int) -> None:
        while k > 0:
            parent = (k - 1) // 2
            if self._less(k, parent):
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sink(self, k: int) -> None:
        n = len(self._heap)
        while True:
            left = 2 * k + 1
            if left >= n:
                break
            child = left
            right = left + 1
            if right < n and self._less(right, left):
                child = right
            if not self._less(child, k):
                break
            self._swap(k, child)
            k = child


class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: One of VALID_MODES.
            - shortest_distance: minimize total distance.
            - least_transfer: minimize transfers, then distance.
            - comprehensive: minimize distance plus a penalty per transfer.
        max_transfers: Maximum number of allowed transfers, or None for no limit.
        preferred_lines: Lines the passenger prefers; edges on other lines are penalized.
    """

    def __init__(self, mode: str = MODE_SHORTEST_DISTANCE,
                 max_transfers: Optional[int] = None,
                 preferred_lines: Optional[List[str]] = None) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}'. Valid modes: {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines or [])


class _Label:
    """A search label: the best known way of arriving at (vertex, line)."""

    __slots__ = ("vertex", "line", "key", "distance", "transfers", "edge", "prev")

    def __init__(self, vertex: int, line: Optional[str], key: Tuple[float, ...],
                 distance: int, transfers: int, edge: Optional[Edge],
                 prev: Optional["_Label"]) -> None:
        self.vertex = vertex
        self.line = line
        self.key = key
        self.distance = distance
        self.transfers = transfers
        self.edge = edge
        self.prev = prev


class ShortestPath:
    """Dijkstra-based optimal path computation from a single source station.

    The search runs over states (station, line of the arriving edge). This allows
    the algorithm to detect line changes (transfers) at multi-line interchange
    stations and to enforce the transfer limit.

    Attributes:
        dist_to: Mapping from reachable station number to the actual travelled
            distance (meters) of the chosen path.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_vertex(source):
            raise ValueError(f"Source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to: Dict[int, int] = {}
        self._labels: Dict[int, _Label] = {}
        self._run()

    def _key(self, distance: int, transfers: int, pref_off: int) -> Tuple[float, ...]:
        """Build the comparable cost key for a label according to the search mode."""
        pref_penalty = NON_PREFERRED_LINE_PENALTY_METERS * pref_off
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (float(transfers), distance + pref_penalty)
        if mode == MODE_COMPREHENSIVE:
            return (distance + TRANSFER_PENALTY_METERS * transfers + pref_penalty,)
        return (distance + pref_penalty,)

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over the state graph."""
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        start_key = self._key(0, 0, 0)
        start = _Label(self.source, None, start_key, 0, 0, None, None)

        pq = MinPQ()
        pq.insert(start_key, start)
        best_key: Dict[Tuple[int, Optional[str]], Tuple[float, ...]] = {(self.source, None): start_key}
        settled: Set[Tuple[int, Optional[str]]] = set()

        while not pq.is_empty():
            _, label = pq.del_min()
            state = (label.vertex, label.line)
            if state in settled:
                continue
            settled.add(state)

            # The first settled label for a vertex is its optimal label.
            if label.vertex not in self._labels:
                self._labels[label.vertex] = label
                self.dist_to[label.vertex] = label.distance

            for edge in self.graph.adj(label.vertex):
                nxt = edge.other(label.vertex)
                if nxt == label.vertex:
                    continue

                transfers = label.transfers
                if label.line is not None and edge.line != label.line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue

                distance = label.distance + edge.distance
                pref_off = 1 if preferred and edge.line not in preferred else 0
                key = self._key(distance, transfers, pref_off)

                new_state = (nxt, edge.line)
                if new_state in settled:
                    continue
                old = best_key.get(new_state)
                if old is None or key < old:
                    best_key[new_state] = key
                    pq.insert(key, _Label(nxt, edge.line, key, distance, transfers, edge, label))

    def has_path(self, target: int) -> bool:
        """Return True if ``target`` is reachable under the current configuration."""
        return target in self._labels

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return the station sequence and the edge sequence from source to target.

        Returns:
            (stations, edges): stations includes source and target; edges has
            one fewer element. Both are empty if target is unreachable.
        """
        label = self._labels.get(target)
        if label is None:
            return [], []
        vertices: List[int] = []
        edges: List[Edge] = []
        cur: Optional[_Label] = label
        while cur is not None:
            vertices.append(cur.vertex)
            if cur.edge is not None:
                edges.append(cur.edge)
            cur = cur.prev
        vertices.reverse()
        edges.reverse()
        return vertices, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the optimal path to target (0 if unreachable)."""
        label = self._labels.get(target)
        return label.transfers if label is not None else 0
