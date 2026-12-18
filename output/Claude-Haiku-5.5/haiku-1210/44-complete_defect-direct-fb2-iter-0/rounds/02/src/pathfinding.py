"""Shortest-path computation (Dijkstra with a binary-heap priority queue).

The search runs over states (station, current_line[, transfers]) so that line
changes (transfers), transfer limits and line preferences can be honoured while
still returning the optimal path for the selected mode.
"""


class MinPQ:
    """Min-priority queue implemented as a binary heap.

    Items are stored with an explicit numeric priority; ties are never compared
    on the item itself, so items may be arbitrary objects.
    """

    def __init__(self):
        self._heap = []  # list of (priority, item)

    def insert(self, priority, item):
        """Insert ``item`` with ``priority`` (O(log n))."""
        self._heap.append((priority, item))
        self._swim(len(self._heap) - 1)

    def del_min(self):
        """Remove and return the (priority, item) pair with smallest priority."""
        if not self._heap:
            raise IndexError("priority queue underflow")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sink(0)
        return top

    def min_priority(self):
        """Return the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self):
        return not self._heap

    def __len__(self):
        return len(self._heap)

    def _swim(self, k):
        heap = self._heap
        while k > 0:
            parent = (k - 1) // 2
            if heap[k][0] < heap[parent][0]:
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
            if child + 1 < n and heap[child + 1][0] < heap[child][0]:
                child += 1
            if heap[child][0] < heap[k][0]:
                heap[k], heap[child] = heap[child], heap[k]
                k = child
            else:
                break


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of "shortest_distance", "least_transfer", "comprehensive".
        max_transfers: maximum allowed number of transfers, or None for no limit.
        preferred_lines: list of preferred line names (may be empty).
    """

    MODES = ("shortest_distance", "least_transfer", "comprehensive")

    # Penalty constants (meters-equivalent search cost)
    TRANSFER_PENALTY_COMPREHENSIVE_M = 300.0
    LEAST_TRANSFER_WEIGHT_M = 1.0e9
    PREFERENCE_PENALTY_M = 500.0

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        if mode not in self.MODES:
            raise ValueError(f"unknown mode '{mode}', expected one of {self.MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])

    def transfer_penalty(self):
        """Return the search-cost penalty added for each transfer."""
        if self.mode == "least_transfer":
            return self.LEAST_TRANSFER_WEIGHT_M
        if self.mode == "comprehensive":
            return self.TRANSFER_PENALTY_COMPREHENSIVE_M
        return 0.0


class ShortestPath:
    """Dijkstra-based optimal path finder from a single source station.

    Attributes:
        source: source station number.
        dist_to: dict station number -> actual travelled distance (meters) of the
            optimal path found to that station.
    """

    def __init__(self, graph, source, config=None):
        self._graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self.cost_to = {}
        self._best_state = {}   # station -> optimal state reaching it
        self._pred = {}         # state -> (previous state, Edge) or None
        self._run()

    def _run(self):
        cfg = self.config
        track_transfers = cfg.max_transfers is not None
        transfer_penalty = cfg.transfer_penalty()
        preferred = set(cfg.preferred_lines)

        start = (self.source, None, 0)
        cost_of = {start: 0.0}
        dist_of = {start: 0.0}
        pred = {start: None}

        pq = MinPQ()
        pq.insert(0.0, start)

        while not pq.is_empty():
            cost, state = pq.del_min()
            if cost > cost_of[state]:
                continue  # stale queue entry
            vertex, line, transfers = state

            # The first time a station is settled, it has its optimal state.
            if vertex not in self._best_state:
                self._best_state[vertex] = state
                self.dist_to[vertex] = dist_of[state]
                self.cost_to[vertex] = cost

            for edge in self._graph.adjacent(vertex):
                nxt = edge.other(vertex)
                switch = 1 if (line is not None and edge.line != line) else 0
                new_transfers = transfers + switch
                if track_transfers and new_transfers > cfg.max_transfers:
                    continue

                step = edge.distance + switch * transfer_penalty
                if preferred and edge.line not in preferred:
                    step += PathfindingConfig.PREFERENCE_PENALTY_M
                new_cost = cost + step
                new_state = (nxt, edge.line, new_transfers if track_transfers else 0)

                if new_state in cost_of and new_cost >= cost_of[new_state]:
                    continue
                cost_of[new_state] = new_cost
                dist_of[new_state] = dist_of[state] + edge.distance
                pred[new_state] = (state, edge)
                pq.insert(new_cost, new_state)

        self._pred = pred

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the current configuration."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the optimal path to ``target``.

        Returns:
            (stations, edges): ordered station numbers from source to target and
            the list of Edge objects traversed. ([], []) if unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        stations = [target]
        edges = []
        while True:
            link = self._pred.get(state)
            if link is None:
                break
            prev_state, edge = link
            edges.append(edge)
            stations.append(prev_state[0])
            state = prev_state
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the optimal path to ``target``.

        Returns 0 if the target is unreachable.
        """
        _, edges = self.path_with_edges(target)
        count = 0
        for i in range(1, len(edges)):
            if edges[i].line != edges[i - 1].line:
                count += 1
        return count
