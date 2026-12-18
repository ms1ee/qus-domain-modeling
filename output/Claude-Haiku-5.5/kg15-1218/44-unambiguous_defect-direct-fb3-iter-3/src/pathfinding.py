"""Shortest path computation over the subway graph.

The search is Dijkstra's algorithm driven by a binary-heap priority queue
(MinPQ). Because transfer counts depend on the line used to arrive at a
station, the search runs over states (station number, arriving line). The
priority of a state depends on the query mode:

* shortest_distance: accumulated (line-preference adjusted) distance.
* least_transfer:    (number of transfers, accumulated distance).
* comprehensive:     distance + TRANSFER_PENALTY_M * number of transfers.

Dijkstra's algorithm needs non-negative costs, which all modes satisfy.
"""

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance (meters) charged for each transfer in comprehensive mode.
TRANSFER_PENALTY_M = 800.0
# Cost multiplier for edges on lines outside the user's preference list.
PREFERRED_LINE_FACTOR = 1.2


class MinPQ:
    """Array-based binary min-heap priority queue.

    Items with equal priority are returned in insertion order, which keeps
    the behaviour deterministic.
    """

    def __init__(self):
        self._heap = []  # entries: (priority, sequence number, item)
        self._seq = 0

    def insert(self, priority, item):
        """Insert ``item`` with the given ``priority``."""
        self._heap.append((priority, self._seq, item))
        self._seq += 1
        self._sift_up(len(self._heap) - 1)

    def min(self):
        """Return the item with the smallest priority without removing it."""
        if self.is_empty():
            raise IndexError("priority queue is empty")
        return self._heap[0][2]

    def del_min(self):
        """Remove and return ``(priority, item)`` with the smallest priority."""
        if self.is_empty():
            raise IndexError("priority queue is empty")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sift_down(0)
        return top[0], top[2]

    def is_empty(self):
        """Return True when the queue holds no items."""
        return not self._heap

    def size(self):
        """Return the number of items in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)

    def _less(self, i, j):
        return (self._heap[i][0], self._heap[i][1]) < (self._heap[j][0], self._heap[j][1])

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


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum number of transfers allowed, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []


class ShortestPath:
    """Single-source optimal path search using Dijkstra's algorithm.

    Args:
        graph: The Graph to search.
        source: Station number of the starting station.
        config: Optional PathfindingConfig; defaults to shortest-distance mode.

    Attributes:
        dist_to: dict mapping station number -> actual distance in meters of
            the chosen path from the source (only reachable stations appear).
    """

    def __init__(self, graph, source, config=None):
        if source not in graph:
            raise ValueError(f"source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()

        self.dist_to = {}
        self._key = {}        # state -> priority key used by the queue
        self._cost = {}       # state -> weighted accumulated cost
        self._dist = {}       # state -> actual accumulated distance (m)
        self._transfers = {}  # state -> transfers so far
        self._edge_to = {}    # state -> (previous state, Edge)
        self._best_state = {} # station number -> best state reaching it

        self._run()
        self._select_best_states()

    # ----- algorithm -----------------------------------------------------
    def _priority(self, cost, transfers):
        """Compute the queue priority for a state according to the mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, cost)
        if mode == MODE_COMPREHENSIVE:
            return cost + TRANSFER_PENALTY_M * transfers
        return cost

    def _run(self):
        """Run Dijkstra's algorithm over (station, line) states."""
        start = (self.source, None)
        self._cost[start] = 0.0
        self._dist[start] = 0.0
        self._transfers[start] = 0
        self._key[start] = self._priority(0.0, 0)

        pq = MinPQ()
        pq.insert(self._key[start], start)

        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)
        settled = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)

            station, line = state
            cost = self._cost[state]
            dist = self._dist[state]
            transfers = self._transfers[state]

            for edge in self.graph.adj(station):
                nxt = edge.other(station)
                new_transfers = transfers + (1 if line is not None and edge.line != line else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                factor = PREFERRED_LINE_FACTOR if preferred and edge.line not in preferred else 1.0
                new_cost = cost + edge.distance * factor
                next_state = (nxt, edge.line)
                if next_state in settled:
                    continue

                key = self._priority(new_cost, new_transfers)
                old_key = self._key.get(next_state)
                if old_key is None or key < old_key:
                    self._key[next_state] = key
                    self._cost[next_state] = new_cost
                    self._dist[next_state] = dist + edge.distance
                    self._transfers[next_state] = new_transfers
                    self._edge_to[next_state] = (state, edge)
                    pq.insert(key, next_state)

    def _select_best_states(self):
        """Choose, for every reachable station, the best arriving state."""
        best = {}
        for state, key in self._key.items():
            station = state[0]
            if station not in best or key < self._key[best[station]]:
                best[station] = state
        best[self.source] = (self.source, None)
        self._best_state = best
        self.dist_to = {station: self._dist[state] for station, state in best.items()}

    # ----- public queries ----------------------------------------------
    def has_path_to(self, target):
        """Return True if ``target`` (station number) is reachable."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the optimal path from the source to ``target``.

        Returns:
            tuple: (list of station numbers from source to target,
                    list of Edge objects along the path).
            If the target is unreachable, ``([], [])`` is returned.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        stations = [state[0]]
        edges = []
        while state in self._edge_to:
            previous, edge = self._edge_to[state]
            edges.append(edge)
            stations.append(previous[0])
            state = previous
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the optimal path to ``target``.

        Returns 0 if the target is unreachable.
        """
        if target not in self._best_state:
            return 0
        return self._transfers[self._best_state[target]]
