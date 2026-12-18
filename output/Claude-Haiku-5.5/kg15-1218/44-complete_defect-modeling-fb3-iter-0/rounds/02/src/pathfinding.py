"""
Path finding for the Beijing Subway network.

Implements a binary min-heap priority queue (``MinPQ``) and a Dijkstra-based
shortest path search (``ShortestPath``). The search runs over states of the
form ``(station_number, line_of_arrival)`` so that line changes (transfers)
can be counted exactly, which allows the transfer limit and the
least-transfer / comprehensive modes to be handled correctly at multi-line
interchange stations.
"""

from typing import Dict, List, Optional, Tuple

try:
    from .models import Edge, Graph
except ImportError:  # executed when the file is run outside a package
    from models import Edge, Graph


#: Penalty (in meters-equivalent) added per transfer in comprehensive mode.
TRANSFER_PENALTY_M = 1000.0
#: Penalty (in meters-equivalent) added per edge that is not on a preferred line.
LINE_PREFERENCE_PENALTY_M = 500.0

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

State = Tuple[int, Optional[str]]


class MinPQ:
    """
    Min priority queue implemented as a binary heap stored in two parallel arrays.

    Insertion and removal run in O(log n), which gives Dijkstra's algorithm its
    O((V + E) log V) running time.
    """

    def __init__(self) -> None:
        self._keys: list = []
        self._items: list = []

    def __len__(self) -> int:
        return len(self._keys)

    def size(self) -> int:
        """Return the number of stored items."""
        return len(self._keys)

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._keys

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._keys:
            raise IndexError("priority queue is empty")
        return self._keys[0]

    def insert(self, key, item) -> None:
        """Insert an item with the given priority key."""
        self._keys.append(key)
        self._items.append(item)
        self._swim(len(self._keys) - 1)

    def del_min(self) -> Tuple[object, object]:
        """Remove and return the ``(key, item)`` pair with the smallest key."""
        if not self._keys:
            raise IndexError("priority queue underflow")
        key = self._keys[0]
        item = self._items[0]
        last_key = self._keys.pop()
        last_item = self._items.pop()
        if self._keys:
            self._keys[0] = last_key
            self._items[0] = last_item
            self._sink(0)
        return key, item

    def _swim(self, index: int) -> None:
        """Move the element at ``index`` up while it is smaller than its parent."""
        while index > 0:
            parent = (index - 1) // 2
            if not self._keys[index] < self._keys[parent]:
                break
            self._swap(index, parent)
            index = parent

    def _sink(self, index: int) -> None:
        """Move the element at ``index`` down until the heap property holds."""
        size = len(self._keys)
        while True:
            child = 2 * index + 1
            if child >= size:
                break
            if child + 1 < size and self._keys[child + 1] < self._keys[child]:
                child += 1
            if not self._keys[child] < self._keys[index]:
                break
            self._swap(index, child)
            index = child

    def _swap(self, i: int, j: int) -> None:
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._items[i], self._items[j] = self._items[j], self._items[i]


class PathfindingConfig:
    """
    Settings that influence path search.

    Attributes:
        mode: one of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: maximum number of allowed transfers, or None for no limit.
        preferred_lines: lines that are preferred; edges on other lines are penalized.
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[List[str]] = None,
    ) -> None:
        if mode not in MODES:
            raise ValueError(f"Unknown mode '{mode}'. Choose from {', '.join(MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines or [])


class ShortestPath:
    """
    Dijkstra's shortest path search from a single source station.

    Results:
        dist_to: real travelled distance (meters) to every reached station.
        path_with_edges(target): station numbers and edges of the chosen path.
        get_transfer_count(target): number of line changes on the chosen path.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_vertex(source):
            raise ValueError(f"Unknown source station number: {source}")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to: Dict[int, float] = {}
        self._start: State = (source, None)
        self._final_state: Dict[int, State] = {}
        self._parent: Dict[State, Tuple[State, Edge]] = {}
        self._search()

    # ----- cost model --------------------------------------------------------
    def _key(self, weighted: float, transfers: int) -> tuple:
        """Priority key of a search state according to the configured mode."""
        mode = self.config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            return (weighted,)
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, weighted)
        return (weighted + TRANSFER_PENALTY_M * transfers,)

    def _preference_penalty(self, edge: Edge) -> float:
        """Penalty for traversing an edge that is not on a preferred line."""
        preferred = self.config.preferred_lines
        if not preferred or edge.line in preferred:
            return 0.0
        return LINE_PREFERENCE_PENALTY_M

    # ----- search ------------------------------------------------------------
    def _search(self) -> None:
        """Run Dijkstra's algorithm over (station, line) states."""
        cfg = self.config
        start = self._start
        # state -> (weighted cost, real distance, transfers)
        info: Dict[State, Tuple[float, float, int]] = {start: (0.0, 0.0, 0)}
        best: Dict[State, tuple] = {start: self._key(0.0, 0)}
        pq = MinPQ()
        pq.insert(best[start], start)

        while not pq.is_empty():
            key, state = pq.del_min()
            if key != best[state]:
                continue  # stale queue entry
            node, line = state
            weighted, real, transfers = info[state]

            if node not in self._final_state:
                self._final_state[node] = state
                self.dist_to[node] = real

            for edge in self.graph.adjacent(node):
                nxt = edge.other(node)
                new_transfers = transfers + (1 if line is not None and line != edge.line else 0)
                if cfg.max_transfers is not None and new_transfers > cfg.max_transfers:
                    continue
                new_real = real + edge.distance
                new_weighted = weighted + edge.distance + self._preference_penalty(edge)
                nstate: State = (nxt, edge.line)
                new_key = self._key(new_weighted, new_transfers)
                old = best.get(nstate)
                if old is None or new_key < old:
                    best[nstate] = new_key
                    info[nstate] = (new_weighted, new_real, new_transfers)
                    self._parent[nstate] = (state, edge)
                    pq.insert(new_key, nstate)

    # ----- queries -----------------------------------------------------------
    def has_path_to(self, target: int) -> bool:
        """Return True if ``target`` is reachable under the current settings."""
        return target in self._final_state

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """
        Reconstruct the path from the source to ``target``.

        Returns:
            (station numbers from source to target, edges traversed in order).
            Both lists are empty if the target is unreachable.
        """
        if target not in self._final_state:
            return [], []
        state = self._final_state[target]
        nodes: List[int] = []
        edges: List[Edge] = []
        while state != self._start:
            nodes.append(state[0])
            prev_state, edge = self._parent[state]
            edges.append(edge)
            state = prev_state
        nodes.append(self.source)
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the path to ``target``."""
        _, edges = self.path_with_edges(target)
        return sum(1 for a, b in zip(edges, edges[1:]) if a.line != b.line)
