"""Path calculation: Dijkstra's shortest path with transfer-aware states.

Algorithm overview
------------------
Plain Dijkstra cannot count line changes, so the search runs over states
``(station, line_of_arrival, transfers_so_far)``. Traversing an edge that
belongs to a different line than the arriving one at the same station is a
transfer. Costs are tuples compared lexicographically and are additive, so
the classic Dijkstra invariants hold.

Modes
-----
- ``shortest_distance``: minimize total distance (meters); transfers break ties.
- ``least_transfer``: minimize transfers; distance breaks ties.
- ``comprehensive``: minimize estimated time (1.5 min/km + 5 min/transfer);
  distance breaks ties.

Non-preferred lines (when ``preferred_lines`` is set) incur a penalty.
``max_transfers`` prunes states that exceed the limit. When no limit is set,
the search is capped at ``DEFAULT_TRANSFER_CAP`` transfers, which is far above
any practical Beijing Subway itinerary.
"""

import itertools  # noqa: F401  (kept for potential extensions)

from fare_calculator import MINUTES_PER_KM, MINUTES_PER_TRANSFER
from models import normalize_line

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

NON_PREFERRED_LINE_PENALTY_M = 1000.0    # penalty in meters-equivalent (shortest / least modes)
NON_PREFERRED_LINE_PENALTY_MIN = 2.0     # penalty in minutes (comprehensive mode)
DEFAULT_TRANSFER_CAP = 10                # search cap when max_transfers is None


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum allowed transfers, or None for no explicit limit.
        preferred_lines: List of preferred line names (empty means no preference).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise TypeError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        if preferred_lines is None:
            preferred_lines = []
        elif isinstance(preferred_lines, str):
            preferred_lines = [preferred_lines]
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = [str(line).strip() for line in preferred_lines if str(line).strip()]

    def is_non_preferred(self, line) -> bool:
        """Return True if a preference is set and ``line`` is not one of the preferred lines."""
        if not self.preferred_lines:
            return False
        target = normalize_line(line)
        return all(normalize_line(pref) != target for pref in self.preferred_lines)


class MinPQ:
    """Binary min-heap priority queue.

    Entries are ordered by key; a monotonically increasing sequence number
    breaks ties so that items themselves are never compared. Insert and
    delete-min run in O(log n).
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert ``item`` with priority ``key``."""
        self._heap.append((key, next(self._counter), item))
        self._sift_up(len(self._heap) - 1)

    def min(self):
        """Return ``(key, item)`` of the smallest entry without removing it."""
        if not self._heap:
            raise IndexError("min() on empty priority queue")
        entry = self._heap[0]
        return entry[0], entry[2]

    def del_min(self):
        """Remove and return ``(key, item)`` of the smallest entry."""
        if not self._heap:
            raise IndexError("del_min() on empty priority queue")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sift_down(0)
        return top[0], top[2]

    def is_empty(self) -> bool:
        return not self._heap

    def size(self) -> int:
        return len(self._heap)

    def __len__(self):
        return len(self._heap)

    def _less(self, i, j) -> bool:
        a = self._heap[i]
        b = self._heap[j]
        return (a[0], a[1]) < (b[0], b[1])

    def _swap(self, i, j):
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]

    def _sift_up(self, k):
        while k > 0:
            parent = (k - 1) // 2
            if self._less(k, parent):
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sift_down(self, k):
        n = len(self._heap)
        while True:
            left = 2 * k + 1
            right = left + 1
            smallest = k
            if left < n and self._less(left, smallest):
                smallest = left
            if right < n and self._less(right, smallest):
                smallest = right
            if smallest == k:
                break
            self._swap(k, smallest)
            k = smallest


class ShortestPath:
    """Single-source shortest path computation over a ``Graph``.

    Attributes:
        dist_to: Mapping station number -> total distance in meters of the
            selected route from the source (only reachable stations).
        source: The source station number.
        config: The ``PathfindingConfig`` in use.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Source vertex {source!r} is not in the graph")
        self._graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()

        self.dist_to = {}
        self._transfers_to = {}
        self._best_state = {}      # station number -> best state reaching it
        self._state_cost = {}      # state -> cost tuple
        self._state_pred = {}      # state -> (previous state, Edge) or None
        self._state_dist = {}      # state -> distance in meters along its route

        self._run_dijkstra()
        self._summarize()

    def _increment(self, edge, transfer, non_preferred):
        """Return the additive cost increment (tuple) for traversing ``edge``."""
        dist = float(edge.distance)
        t = 1.0 if transfer else 0.0
        penalty_flag = 1.0 if non_preferred else 0.0
        mode = self.config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            return (dist + penalty_flag * NON_PREFERRED_LINE_PENALTY_M, t)
        if mode == MODE_LEAST_TRANSFER:
            return (t, dist + penalty_flag * NON_PREFERRED_LINE_PENALTY_M)
        # comprehensive: estimated time in minutes, distance as tie-breaker
        minutes = (dist / 1000.0) * MINUTES_PER_KM + t * MINUTES_PER_TRANSFER \
            + penalty_flag * NON_PREFERRED_LINE_PENALTY_MIN
        return (minutes, dist)

    def _run_dijkstra(self):
        """Run Dijkstra's algorithm over (station, line, transfers) states."""
        cap = self.config.max_transfers
        if cap is None:
            cap = DEFAULT_TRANSFER_CAP

        start = (self.source, None, 0)
        self._state_cost[start] = (0.0, 0.0)
        self._state_pred[start] = None
        self._state_dist[start] = 0.0

        pq = MinPQ()
        pq.insert((0.0, 0.0), start)
        finalized = set()

        while not pq.is_empty():
            cost, state = pq.del_min()
            if state in finalized:
                continue
            finalized.add(state)
            node, line_in, transfers = state

            for edge in self._graph.adjacent(node):
                next_node = edge.other(node)
                transfer = line_in is not None and line_in != edge.line
                next_transfers = transfers + (1 if transfer else 0)
                if next_transfers > cap:
                    continue
                increment = self._increment(
                    edge, transfer, self.config.is_non_preferred(edge.line)
                )
                new_cost = (cost[0] + increment[0], cost[1] + increment[1])
                next_state = (next_node, edge.line, next_transfers)
                if next_state in finalized:
                    continue
                known = self._state_cost.get(next_state)
                if known is not None and new_cost >= known:
                    continue
                self._state_cost[next_state] = new_cost
                self._state_pred[next_state] = (state, edge)
                self._state_dist[next_state] = self._state_dist[state] + edge.distance
                pq.insert(new_cost, next_state)

    def _summarize(self):
        """Select the best state for every reachable station."""
        for state, cost in self._state_cost.items():
            node = state[0]
            current = self._best_state.get(node)
            if current is None or cost < self._state_cost[current]:
                self._best_state[node] = state
        for node, state in self._best_state.items():
            self.dist_to[node] = self._state_dist[state]
            self._transfers_to[node] = state[2]

    def has_path(self, target) -> bool:
        """Return True if ``target`` is reachable from the source."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the route to ``target`` as ``(station numbers, edges)``.

        The station list starts with the source and ends with ``target``;
        the edge list has one fewer element. If ``target`` is unreachable,
        ``([], [])`` is returned.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        nodes = []
        edges = []
        while True:
            nodes.append(state[0])
            predecessor = self._state_pred[state]
            if predecessor is None:
                break
            previous_state, edge = predecessor
            edges.append(edge)
            state = previous_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target) -> int:
        """Return the number of transfers on the selected route to ``target``.

        Returns 0 for the source or for unreachable stations (use ``has_path`` to distinguish).
        """
        return self._transfers_to.get(target, 0)
