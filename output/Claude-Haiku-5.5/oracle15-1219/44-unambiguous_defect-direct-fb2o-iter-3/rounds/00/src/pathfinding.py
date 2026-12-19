"""Shortest path computation with Dijkstra's algorithm over the subway graph.

The search runs over states ``(station_number, line)`` so that line changes
(transfers) can be counted and penalised. The base weight of every edge is its
distance in meters. Depending on the configured mode, each transfer adds a
penalty, and edges outside the preferred lines add a small preference penalty.
"""


class MinPQ:
    """Binary min-heap priority queue.

    Items with equal priority are served in insertion order. Each entry is
    stored as ``(priority, sequence, item)`` so items are never compared.
    """

    def __init__(self):
        self._heap = []
        self._seq = 0

    def __len__(self):
        return len(self._heap)

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    def size(self):
        """Number of items in the queue."""
        return len(self._heap)

    def insert(self, priority, item):
        """Insert an item with the given priority. O(log n)."""
        self._seq += 1
        self._heap.append((priority, self._seq, item))
        self._swim(len(self._heap) - 1)

    def min(self):
        """Return ``(priority, item)`` of the smallest element without removing it."""
        if not self._heap:
            raise IndexError("MinPQ is empty")
        top = self._heap[0]
        return top[0], top[2]

    def del_min(self):
        """Remove and return ``(priority, item)`` of the smallest element. O(log n)."""
        if not self._heap:
            raise IndexError("MinPQ is empty")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sink(0)
        return top[0], top[2]

    def _swim(self, k):
        heap = self._heap
        while k > 0:
            parent = (k - 1) // 2
            if heap[k][:2] < heap[parent][:2]:
                heap[k], heap[parent] = heap[parent], heap[k]
                k = parent
            else:
                break

    def _sink(self, k):
        heap = self._heap
        n = len(heap)
        while True:
            left = 2 * k + 1
            right = left + 1
            smallest = k
            if left < n and heap[left][:2] < heap[smallest][:2]:
                smallest = left
            if right < n and heap[right][:2] < heap[smallest][:2]:
                smallest = right
            if smallest == k:
                break
            heap[k], heap[smallest] = heap[smallest], heap[k]
            k = smallest


class PathfindingConfig:
    """Options that control how routes are computed.

    Attributes:
        mode: one of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: maximum number of allowed transfers, or None for no limit.
        preferred_lines: list of line names; edges on other lines get a penalty.
    """

    MODES = ("shortest_distance", "least_transfer", "comprehensive")

    # Penalty (in meters of equivalent cost) added for every transfer.
    TRANSFER_PENALTY = {
        "shortest_distance": 0.0,
        "least_transfer": 1_000_000.0,   # transfers dominate, distance breaks ties
        "comprehensive": 1500.0,         # balance between distance and transfers
    }
    # Penalty for riding a line outside the preferred set (when one is given).
    PREFERENCE_PENALTY = 300.0

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []
        self.validate()

    def validate(self):
        """Raise ValueError if any option is invalid."""
        if self.mode not in self.MODES:
            raise ValueError(f"Unsupported mode '{self.mode}', choose from {', '.join(self.MODES)}")
        if self.max_transfers is not None:
            if (not isinstance(self.max_transfers, int) or isinstance(self.max_transfers, bool)
                    or self.max_transfers < 0):
                raise ValueError("max_transfers must be a non-negative integer")
        if not all(isinstance(line, str) for line in self.preferred_lines):
            raise ValueError("preferred_lines must be a list of strings")

    @property
    def transfer_penalty(self):
        """Penalty added per transfer for the configured mode."""
        return self.TRANSFER_PENALTY[self.mode]


class ShortestPath:
    """Single-source shortest paths using Dijkstra's algorithm.

    Complexity is O((V + E) log V) with the binary-heap ``MinPQ``.

    Attributes:
        dist_to: dict station number -> minimal search cost (meters plus any
            transfer/preference penalties). For ``shortest_distance`` without
            preferences this equals the real distance in meters.
        transfers_to: dict station number -> number of transfers on the chosen path.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self.transfers_to = {}
        self._best_state = {}   # station -> (station, line) state reached first (= cheapest)
        self._edge_to = {}      # state -> (previous state, edge) or None for the source
        self._trans_of = {}     # state -> transfers used so far
        self._run()

    def _run(self):
        graph = self.graph
        config = self.config
        penalty = config.transfer_penalty
        max_transfers = config.max_transfers
        preferred = set(config.preferred_lines)

        start = (self.source, None)
        cost_of = {start: 0.0}
        self._trans_of = {start: 0}
        self._edge_to = {start: None}
        done = set()

        pq = MinPQ()
        pq.insert(0.0, start)

        while not pq.is_empty():
            cost, state = pq.del_min()
            if state in done:
                continue
            done.add(state)
            node, line = state

            if node not in self._best_state:
                self._best_state[node] = state
                self.dist_to[node] = cost
                self.transfers_to[node] = self._trans_of[state]

            for edge in graph.adjacent(node):
                nxt = edge.other(node)
                is_transfer = line is not None and edge.line != line
                transfers = self._trans_of[state] + (1 if is_transfer else 0)
                if max_transfers is not None and transfers > max_transfers:
                    continue
                step = float(edge.distance)
                if is_transfer:
                    step += penalty
                if preferred and edge.line not in preferred:
                    step += PathfindingConfig.PREFERENCE_PENALTY
                new_cost = cost + step
                next_state = (nxt, edge.line)
                if next_state in done:
                    continue
                if next_state not in cost_of or new_cost < cost_of[next_state]:
                    cost_of[next_state] = new_cost
                    self._trans_of[next_state] = transfers
                    self._edge_to[next_state] = (state, edge)
                    pq.insert(new_cost, next_state)

    def has_path_to(self, target):
        """Return True if ``target`` is reachable from the source under the constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the station sequence and edges of the shortest path to ``target``.

        Returns:
            tuple: (list of station numbers from source to target,
                    list of Edge objects along the path).
            If the target is unreachable, returns ([], []).
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        nodes = []
        edges = []
        while True:
            nodes.append(state[0])
            entry = self._edge_to.get(state)
            if entry is None:
                break
            previous, edge = entry
            edges.append(edge)
            state = previous
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to ``target`` (0 if unreachable)."""
        if target not in self._best_state:
            return 0
        return self._trans_of[self._best_state[target]]

    def distance_meters(self, target):
        """Return the real travelled distance in meters to ``target`` (0 if unreachable)."""
        _, edges = self.path_with_edges(target)
        return sum(edge.distance for edge in edges)
