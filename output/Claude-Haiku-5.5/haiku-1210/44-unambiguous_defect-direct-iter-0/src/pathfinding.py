"""Shortest path search over the subway graph.

Dijkstra's algorithm is run over search states ``(station, arrival line,
transfer count)`` so that transfers, maximum transfer limits and line
preferences can be honoured. The priority queue is a binary min-heap
(``MinPQ``), giving O((V+E) log V) behaviour for the search.
"""

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")

# Extra cost (in equivalent metres) charged for each transfer in comprehensive mode.
TRANSFER_PENALTY_M = 800
# Extra cost (in equivalent metres) charged for each edge outside the preferred lines.
LINE_PREFERENCE_PENALTY_M = 300


class MinPQ:
    """Minimum priority queue implemented as an array-based binary heap.

    Each entry is stored as ``(key, sequence, value)``. The monotonically
    increasing sequence number guarantees unique ordering so that values
    themselves are never compared.
    """

    def __init__(self):
        self._heap = []
        self._counter = 0

    def __len__(self):
        return len(self._heap)

    def is_empty(self):
        """Return True if the queue holds no entries."""
        return not self._heap

    def insert(self, key, value):
        """Insert ``value`` with priority ``key``."""
        self._counter += 1
        self._heap.append((key, self._counter, value))
        self._swim(len(self._heap) - 1)

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def del_min(self):
        """Remove and return ``(key, value)`` with the smallest key."""
        heap = self._heap
        if not heap:
            raise IndexError("priority queue is empty")
        top = heap[0]
        last = heap.pop()
        if heap:
            heap[0] = last
            self._sink(0)
        return top[0], top[2]

    def _swim(self, k):
        heap = self._heap
        while k > 0:
            parent = (k - 1) // 2
            if heap[k] < heap[parent]:
                heap[k], heap[parent] = heap[parent], heap[k]
                k = parent
            else:
                break

    def _sink(self, k):
        heap = self._heap
        n = len(heap)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            right = child + 1
            if right < n and heap[right] < heap[child]:
                child = right
            if heap[child] < heap[k]:
                heap[k], heap[child] = heap[child], heap[k]
                k = child
            else:
                break


class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: one of ``VALID_MODES``.
        max_transfers: maximum allowed number of transfers, or None for no limit.
        preferred_lines: list of line names that are favoured.
    """

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}'; expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class ShortestPath:
    """Dijkstra-based path search from a single source station.

    Attributes:
        source: station number of the start station.
        config: the ``PathfindingConfig`` used for the search.
        dist_to: dict mapping reachable station number to the real travelled
            distance (metres) of the chosen path to that station.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Source station {source} is not in the graph")
        self._graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self._transfers = {}
        self._best_state = {}
        self._prev = {}
        self._metrics = {}
        self._run()

    # ----- scoring --------------------------------------------------------
    def _score(self, penalized_distance, transfers):
        """Convert accumulated metrics into a comparable cost tuple for the mode."""
        mode = self.config.mode
        if mode == "least_transfer":
            return (transfers, penalized_distance)
        if mode == "comprehensive":
            return (penalized_distance + TRANSFER_PENALTY_M * transfers,)
        return (penalized_distance,)

    # ----- search ---------------------------------------------------------
    def _run(self):
        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        start = (self.source, None, 0)
        self._prev[start] = None
        self._metrics[start] = (0, 0, 0)
        best = {start: self._score(0, 0)}

        pq = MinPQ()
        pq.insert(best[start], start)

        while not pq.is_empty():
            score, state = pq.del_min()
            if score > best[state]:
                continue  # stale entry
            vertex, line, transfers = state
            real_dist, pen_dist, _ = self._metrics[state]

            for edge in self._graph.adj(vertex):
                neighbour = edge.other(vertex)
                is_transfer = line is not None and edge.line != line
                new_transfers = transfers + (1 if is_transfer else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                penalty = 0
                if preferred and edge.line not in preferred:
                    penalty = LINE_PREFERENCE_PENALTY_M

                new_real = real_dist + edge.weight
                new_pen = pen_dist + edge.weight + penalty
                new_state = (neighbour, edge.line, new_transfers)
                new_score = self._score(new_pen, new_transfers)

                if new_state not in best or new_score < best[new_state]:
                    best[new_state] = new_score
                    self._prev[new_state] = (state, edge)
                    self._metrics[new_state] = (new_real, new_pen, new_transfers)
                    pq.insert(new_score, new_state)

        # Pick the best search state for every reached station.
        for state, score in best.items():
            station = state[0]
            current = self._best_state.get(station)
            if current is None or score < best[current]:
                self._best_state[station] = state

        for station, state in self._best_state.items():
            real_dist, _, transfers = self._metrics[state]
            self.dist_to[station] = real_dist
            self._transfers[station] = transfers

    # ----- queries --------------------------------------------------------
    def has_path_to(self, target):
        """Return True if ``target`` is reachable from the source."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return ``(stations, edges)`` for the best path to ``target``.

        ``stations`` is the ordered list of station numbers from source to
        target; ``edges`` is the ordered list of traversed ``Edge`` objects.
        Both lists are empty if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        stations = []
        edges = []
        while True:
            stations.append(state[0])
            prev = self._prev[state]
            if prev is None:
                break
            prev_state, edge = prev
            edges.append(edge)
            state = prev_state
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the best path to ``target``.

        Returns 0 if the target is unreachable.
        """
        return self._transfers.get(target, 0)
