"""Path finding: priority queue, pathfinding configuration and Dijkstra-based shortest paths."""

import itertools

from src.models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Penalty (in meters-equivalent) added per transfer in comprehensive mode.
TRANSFER_PENALTY_METERS = 500.0


class PathNotFoundError(Exception):
    """Raised when no path satisfies the query (unreachable or over the transfer limit)."""


class MinPQ:
    """Binary min-heap priority queue.

    Entries are ordered by priority; a monotonically increasing sequence number
    breaks ties so that items themselves are never compared.
    """

    def __init__(self):
        self.heap: list[tuple] = []
        self._counter = itertools.count()

    @property
    def size(self) -> int:
        """Number of entries currently in the queue."""
        return len(self.heap)

    def __len__(self) -> int:
        return len(self.heap)

    def is_empty(self) -> bool:
        """Return True if the queue has no entries."""
        return not self.heap

    def insert(self, priority, item) -> None:
        """Insert an item with the given priority in O(log n)."""
        self.heap.append((priority, next(self._counter), item))
        self._sift_up(len(self.heap) - 1)

    def min(self):
        """Return (priority, item) with the smallest priority without removing it."""
        if not self.heap:
            raise IndexError("priority queue is empty")
        priority, _, item = self.heap[0]
        return priority, item

    def del_min(self):
        """Remove and return (priority, item) with the smallest priority in O(log n)."""
        if not self.heap:
            raise IndexError("priority queue is empty")
        top = self.heap[0]
        last = self.heap.pop()
        if self.heap:
            self.heap[0] = last
            self._sift_down(0)
        return top[0], top[2]

    def _less(self, i: int, j: int) -> bool:
        return (self.heap[i][0], self.heap[i][1]) < (self.heap[j][0], self.heap[j][1])

    def _swap(self, i: int, j: int) -> None:
        self.heap[i], self.heap[j] = self.heap[j], self.heap[i]

    def _sift_up(self, k: int) -> None:
        while k > 0:
            parent = (k - 1) // 2
            if self._less(k, parent):
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sift_down(self, k: int) -> None:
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


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum number of allowed transfers, or None for no limit.
        preferred_lines: lines preferred by the passenger; edges on other lines
            are used as a tie-breaker only.
    """

    def __init__(self, mode: str = MODE_COMPREHENSIVE, max_transfers: int | None = None,
                 preferred_lines: list[str] | None = None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown path mode '{mode}'. Valid modes: {', '.join(VALID_MODES)}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: list[str] = list(preferred_lines or [])


class _Label:
    """Best known label of a search state (station, current line)."""

    __slots__ = ("key", "distance", "transfers", "nonpreferred", "prev", "edge")

    def __init__(self, key, distance, transfers, nonpreferred, prev, edge):
        self.key = key
        self.distance = distance
        self.transfers = transfers
        self.nonpreferred = nonpreferred
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Dijkstra-based optimal path search from one source station.

    The search runs over states (station, line of the last edge). This allows
    exact transfer counting: moving onto an edge of a different line from the
    current line counts as one transfer.

    Attributes:
        dist_to: dict mapping station number to the distance (meters) of the
            best path found to it.
    """

    def __init__(self, graph: Graph, source: int, config: PathfindingConfig | None = None):
        if not graph.has_vertex(source):
            raise ValueError(f"Source station number {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to: dict[int, float] = {}
        self._labels: dict[tuple, _Label] = {}
        self._best: dict[int, tuple] = {}
        self._run()

    def _make_key(self, distance: float, transfers: int, nonpreferred: int) -> tuple:
        """Build the comparison key of a label according to the query mode."""
        mode = self.config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            return (distance, nonpreferred)
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, distance, nonpreferred)
        # Comprehensive: distance plus a penalty for every transfer.
        return (distance + TRANSFER_PENALTY_METERS * transfers, nonpreferred)

    def _run(self) -> None:
        """Execute Dijkstra's algorithm with a binary-heap priority queue."""
        cfg = self.config
        preferred = set(cfg.preferred_lines)
        start_state = (self.source, None)
        start_label = _Label(self._make_key(0.0, 0, 0), 0.0, 0, 0, None, None)
        self._labels[start_state] = start_label

        pq = MinPQ()
        pq.insert(start_label.key, start_state)
        done: set[tuple] = set()

        while not pq.is_empty():
            key, state = pq.del_min()
            if state in done:
                continue
            label = self._labels[state]
            if label.key != key:
                continue  # stale queue entry
            done.add(state)

            vertex, line = state
            for edge in self.graph.neighbors(vertex):
                switched = line is not None and edge.line != line
                transfers = label.transfers + (1 if switched else 0)
                if cfg.max_transfers is not None and transfers > cfg.max_transfers:
                    continue
                distance = label.distance + edge.weight
                nonpreferred = label.nonpreferred + (
                    1 if preferred and edge.line not in preferred else 0
                )
                new_state = (edge.dest, edge.line)
                if new_state in done:
                    continue
                new_key = self._make_key(distance, transfers, nonpreferred)
                existing = self._labels.get(new_state)
                if existing is None or new_key < existing.key:
                    self._labels[new_state] = _Label(
                        new_key, distance, transfers, nonpreferred, state, edge
                    )
                    pq.insert(new_key, new_state)

        # Pick the best state for every reachable station.
        for state, label in self._labels.items():
            station = state[0]
            best = self._best.get(station)
            if best is None or label.key < self._labels[best].key:
                self._best[station] = state
        for station, state in self._best.items():
            self.dist_to[station] = self._labels[state].distance
        # The source is always reached with zero cost and no transfers.
        self._best[self.source] = start_state
        self.dist_to[self.source] = 0.0

    def has_path_to(self, target: int) -> bool:
        """Return True if the target station is reachable under the configuration."""
        return target in self._best

    def _best_state(self, target: int) -> tuple:
        if target not in self._best:
            raise PathNotFoundError(
                f"No path found to station number {target} under the current configuration"
            )
        return self._best[target]

    def path_with_edges(self, target: int) -> tuple[list[int], list[Edge]]:
        """Return (station numbers from source to target, edges along the path).

        Raises PathNotFoundError if the target cannot be reached.
        """
        state = self._best_state(target)
        stations: list[int] = []
        edges: list[Edge] = []
        current_state = state
        label = self._labels[current_state]
        while label.prev is not None:
            stations.append(current_state[0])
            edges.append(label.edge)
            current_state = label.prev
            label = self._labels[current_state]
        stations.append(current_state[0])
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the best path to the target."""
        state = self._best_state(target)
        return self._labels[state].transfers
