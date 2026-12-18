"""Priority queue and Dijkstra-based shortest path computation.

Search states are pairs (station_number, line_name) so that line changes can
be detected and counted as transfers. The cost of a state depends on the
query mode:

* shortest_distance: total travel distance in meters.
* least_transfer: transfers are weighted so heavily that they dominate the
  distance (lexicographic order: fewest transfers, then shortest distance).
* comprehensive: distance plus a fixed penalty (in meters) per transfer.

Line preferences add a penalty to edges outside the preferred lines.
"""

import math

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")

# Penalty (in meters-equivalent cost) added for every transfer in comprehensive mode.
COMPREHENSIVE_TRANSFER_PENALTY_M = 1000.0
# Very large penalty so that transfers dominate distance in least_transfer mode.
LEAST_TRANSFER_PENALTY = 1e9
# Penalty (meters-equivalent cost) for riding a line that is not preferred.
LINE_PREFERENCE_PENALTY_M = 500.0


class MinPQ:
    """Min-priority queue implemented as a binary heap.

    Items are stored with numeric keys; ``del_min`` returns the smallest key.
    Insertion and removal are O(log n).
    """

    def __init__(self):
        self._heap = []  # list of (key, item)

    @property
    def size(self):
        """Number of items currently in the queue."""
        return len(self._heap)

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    def insert(self, key, item):
        """Insert ``item`` with priority ``key``."""
        self._heap.append((key, item))
        self._swim(len(self._heap) - 1)

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def del_min(self):
        """Remove and return the (key, item) pair with the smallest key."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sink(0)
        return top

    def _swim(self, k):
        """Move the element at index k up until heap order holds."""
        heap = self._heap
        while k > 0:
            parent = (k - 1) // 2
            if heap[k][0] < heap[parent][0]:
                heap[k], heap[parent] = heap[parent], heap[k]
                k = parent
            else:
                break

    def _sink(self, k):
        """Move the element at index k down until heap order holds."""
        heap = self._heap
        n = len(heap)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and heap[child + 1][0] < heap[child][0]:
                child += 1
            if heap[k][0] <= heap[child][0]:
                break
            heap[k], heap[child] = heap[child], heap[k]
            k = child


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: List of line names that are preferred.
    """

    def __init__(self, mode="shortest_distance", max_transfers=None,
                 preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(
                f"unsupported mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


def _transfer_weight_for_mode(mode):
    """Return the additive cost of a single transfer for the given mode."""
    if mode == "least_transfer":
        return LEAST_TRANSFER_PENALTY
    if mode == "comprehensive":
        return COMPREHENSIVE_TRANSFER_PENALTY_M
    return 0.0


class ShortestPath:
    """Dijkstra-based shortest path computation from a single source station.

    Attributes:
        dist_to: dict mapping station number -> travel distance (meters) of the
            best path found to that station.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_node(source):
            raise ValueError(f"source station {source} is not in the graph")
        self._graph = graph
        self._source = source
        self._config = config if config is not None else PathfindingConfig()
        self._transfer_weight = _transfer_weight_for_mode(self._config.mode)
        self._preferred = set(self._config.preferred_lines)

        self._cost = {}            # state -> accumulated search cost
        self._state_dist = {}      # state -> accumulated distance (meters)
        self._state_transfers = {}  # state -> number of transfers so far
        self._edge_to = {}         # state -> (previous state, edge)
        self._best_state = {}      # station number -> best state reaching it
        self.dist_to = {}

        self._run()

    @property
    def source(self):
        """Station number the search started from."""
        return self._source

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line) states."""
        start = (self._source, None)
        self._cost[start] = 0.0
        self._state_dist[start] = 0.0
        self._state_transfers[start] = 0

        pq = MinPQ()
        pq.insert(0.0, start)
        settled = set()
        max_transfers = self._config.max_transfers

        while not pq.is_empty():
            cost, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)

            node, line = state
            dist = self._state_dist[state]
            transfers = self._state_transfers[state]

            for edge in self._graph.adjacent(node):
                nxt = edge.other(node)
                is_transfer = line is not None and line != edge.line
                new_transfers = transfers + (1 if is_transfer else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                penalty = 0.0
                if self._preferred and edge.line not in self._preferred:
                    penalty = LINE_PREFERENCE_PENALTY_M
                step = edge.weight + penalty
                if is_transfer:
                    step += self._transfer_weight
                new_cost = cost + step

                nstate = (nxt, edge.line)
                if nstate in settled:
                    continue
                old = self._cost.get(nstate)
                if old is None or new_cost < old:
                    self._cost[nstate] = new_cost
                    self._state_dist[nstate] = dist + edge.weight
                    self._state_transfers[nstate] = new_transfers
                    self._edge_to[nstate] = (state, edge)
                    pq.insert(new_cost, nstate)

        # Select the best state for every reachable station.
        for state, c in self._cost.items():
            node = state[0]
            best = self._best_state.get(node)
            if best is None or c < self._cost[best]:
                self._best_state[node] = state
        for node, state in self._best_state.items():
            self.dist_to[node] = self._state_dist[state]

    def has_path(self, target):
        """Return True if ``target`` is reachable under the current configuration."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the best path from the source to ``target``.

        Returns:
            tuple: (list of station numbers from source to target,
                    list of Edge objects traversed between them).
            If the target is unreachable, returns ([], []).
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []
        nodes = [target]
        edges = []
        while state in self._edge_to:
            prev_state, edge = self._edge_to[state]
            edges.append(edge)
            nodes.append(prev_state[0])
            state = prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the best path to ``target``.

        Returns 0 if the target is unreachable.
        """
        state = self._best_state.get(target)
        if state is None:
            return 0
        return self._state_transfers[state]
