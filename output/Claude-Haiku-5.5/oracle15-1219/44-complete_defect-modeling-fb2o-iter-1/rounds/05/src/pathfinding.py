"""Shortest-path computation over the subway graph.

Dijkstra's algorithm is run over the state space (station, current line).
Keeping the current line in the state allows transfers to be counted and
limited, and allows line preferences to be applied. A binary heap based
priority queue (``MinPQ``) keeps the complexity at O((V+E) log V).
"""

from typing import Any, Dict, List, Optional, Tuple

try:
    from models import Edge, Graph
except ImportError:  # imported as part of the ``src`` package
    from src.models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance penalty (meters) added per transfer in comprehensive mode.
TRANSFER_PENALTY_M = 1000.0
# Equivalent distance penalty (meters) added per ride on a non-preferred line.
PREFERENCE_PENALTY_M = 2000.0

State = Tuple[int, Optional[str]]


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: maximum allowed number of transfers, or None for no limit.
        preferred_lines: list of preferred line names (may be empty).
    """

    def __init__(self, mode: str = MODE_SHORTEST_DISTANCE,
                 max_transfers: Optional[int] = None,
                 preferred_lines: Optional[List[str]] = None) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"unsupported mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines) if preferred_lines else []


class MinPQ:
    """Min priority queue implemented as a binary heap.

    Entries are stored as (priority, sequence number, value). The sequence
    number guarantees a stable order for equal priorities and prevents the
    values themselves from ever being compared.
    """

    def __init__(self) -> None:
        self._heap: List[Tuple[Any, int, Any]] = []
        self._seq = 0

    @property
    def size(self) -> int:
        """Number of items currently in the queue."""
        return len(self._heap)

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._heap

    def insert(self, priority: Any, value: Any) -> None:
        """Insert a value with the given priority. O(log n)."""
        self._heap.append((priority, self._seq, value))
        self._seq += 1
        self._sift_up(len(self._heap) - 1)

    def min_priority(self) -> Any:
        """Return the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def delete_min(self) -> Tuple[Any, Any]:
        """Remove and return (priority, value) of the smallest item. O(log n)."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sift_down(0)
        return top[0], top[2]

    def _less(self, i: int, j: int) -> bool:
        a, b = self._heap[i], self._heap[j]
        return (a[0], a[1]) < (b[0], b[1])

    def _swap(self, i: int, j: int) -> None:
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]

    def _sift_up(self, index: int) -> None:
        while index > 0:
            parent = (index - 1) // 2
            if self._less(index, parent):
                self._swap(index, parent)
                index = parent
            else:
                break

    def _sift_down(self, index: int) -> None:
        n = len(self._heap)
        while True:
            left = 2 * index + 1
            right = left + 1
            smallest = index
            if left < n and self._less(left, smallest):
                smallest = left
            if right < n and self._less(right, smallest):
                smallest = right
            if smallest == index:
                break
            self._swap(index, smallest)
            index = smallest


class ShortestPath:
    """Dijkstra-based optimal path computation from a single source station.

    Attributes:
        dist_to: mapping station number -> actual travelled distance (meters)
            of the optimal path found for that station. Only reachable
            stations are included.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_node(source):
            raise ValueError(f"unknown source station number: {source}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to: Dict[int, float] = {}
        # state -> (priority key, distance, transfers, preference penalty)
        self._info: Dict[State, Tuple[Tuple[float, ...], float, int, float]] = {}
        # state -> (previous state, edge used) or None for the source state
        self._prev: Dict[State, Optional[Tuple[State, Edge]]] = {}
        # station number -> best state reaching it
        self._best: Dict[int, State] = {}
        self._search()

    def _make_key(self, transfers: int, distance: float, penalty: float) -> Tuple[float, ...]:
        """Build the comparable priority key for a state according to the mode.

        In shortest-distance mode the actual distance is the primary key, so the
        result is always a minimum-distance path; line preference only breaks ties.
        In the other modes the preference penalty is part of the cost.
        """
        mode = self.config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            return (distance, penalty)
        cost = distance + penalty
        if mode == MODE_LEAST_TRANSFER:
            return (float(transfers), cost)
        return (cost + transfers * TRANSFER_PENALTY_M,)

    def _search(self) -> None:
        """Run Dijkstra's algorithm over the (station, line) state space."""
        start: State = (self.source, None)
        start_key = self._make_key(0, 0.0, 0.0)
        self._info[start] = (start_key, 0.0, 0, 0.0)
        self._prev[start] = None

        pq = MinPQ()
        pq.insert(start_key, start)
        visited = set()
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        while not pq.is_empty():
            _, state = pq.delete_min()
            if state in visited:
                continue
            visited.add(state)
            node, line = state
            _, dist, transfers, penalty = self._info[state]

            for edge in self.graph.get_edges(node):
                nxt = edge.other_end(node)
                is_transfer = line is not None and edge.line != line
                new_transfers = transfers + (1 if is_transfer else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                nstate: State = (nxt, edge.line)
                if nstate in visited:
                    continue
                new_penalty = penalty
                if preferred and edge.line not in preferred:
                    new_penalty += PREFERENCE_PENALTY_M
                new_dist = dist + edge.distance
                key = self._make_key(new_transfers, new_dist, new_penalty)
                old = self._info.get(nstate)
                if old is None or key < old[0]:
                    self._info[nstate] = (key, new_dist, new_transfers, new_penalty)
                    self._prev[nstate] = (state, edge)
                    pq.insert(key, nstate)

        # Select the best state for every reachable station.
        for state, info in self._info.items():
            node = state[0]
            current = self._best.get(node)
            if current is None or info[0] < self._info[current][0]:
                self._best[node] = state
        for node, state in self._best.items():
            self.dist_to[node] = self._info[state][1]

    def has_path(self, target: int) -> bool:
        """Return True if the target station is reachable from the source."""
        return target in self._best

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return the station numbers and edges of the optimal path to ``target``.

        Returns ``([], [])`` if the target is unreachable. For a target equal to
        the source, returns ``([source], [])``.
        """
        if target not in self._best:
            return [], []
        state = self._best[target]
        nodes: List[int] = []
        edges: List[Edge] = []
        while True:
            nodes.append(state[0])
            previous = self._prev[state]
            if previous is None:
                break
            prev_state, edge = previous
            edges.append(edge)
            state = prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the optimal path to ``target``.

        Returns 0 if the target is unreachable.
        """
        if target not in self._best:
            return 0
        return self._info[self._best[target]][2]
