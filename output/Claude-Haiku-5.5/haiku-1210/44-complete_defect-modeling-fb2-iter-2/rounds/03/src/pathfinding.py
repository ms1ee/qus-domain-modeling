"""Path computation: priority queue, configuration and Dijkstra's shortest path.

The search runs over labelled states (station, current_line, transfers_so_far).
Tracking the line allows correct handling of multi-line interchange stations:
changing from one line to another at a station is counted as a transfer.
"""

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Upper bound on transfers explored when no max_transfers limit is configured.
DEFAULT_TRANSFER_CAP = 10
# Comprehensive mode: distance-equivalent cost added per transfer (meters).
TRANSFER_PENALTY_M = 1500.0
# Penalty (meters) added for riding a line that is not in the preference list.
PREFERENCE_PENALTY_M = 1000.0


class PathfindingConfig:
    """Search settings: mode, transfer limit and preferred lines."""

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class MinPQ:
    """Binary min-heap priority queue.

    Entries are (key, item). Keys may be any comparable values (e.g. tuples).
    Ties are broken by insertion order. Insertion and removal run in O(log n).
    """

    def __init__(self, capacity=16):
        if capacity < 1:
            raise ValueError("capacity must be at least 1")
        self.capacity = capacity
        self._heap = []      # entries: (key, sequence, item)
        self._seq = 0

    @property
    def size(self):
        """Number of entries currently stored."""
        return len(self._heap)

    def is_empty(self):
        return not self._heap

    def insert(self, key, item):
        """Add an item with the given priority key."""
        if len(self._heap) >= self.capacity:
            self.capacity *= 2
        self._heap.append((key, self._seq, item))
        self._seq += 1
        self._swim(len(self._heap) - 1)

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("MinPQ is empty")
        return self._heap[0][0]

    def del_min(self):
        """Remove and return (key, item) with the smallest key."""
        if not self._heap:
            raise IndexError("MinPQ is empty")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sink(0)
        return top[0], top[2]

    def _less(self, i, j):
        a = self._heap[i]
        b = self._heap[j]
        return (a[0], a[1]) < (b[0], b[1])

    def _swap(self, i, j):
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]

    def _swim(self, k):
        while k > 0:
            parent = (k - 1) // 2
            if self._less(k, parent):
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sink(self, k):
        n = len(self._heap)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._less(child + 1, child):
                child += 1
            if self._less(child, k):
                self._swap(child, k)
                k = child
            else:
                break


class _Label:
    """Best known label for a search state."""

    __slots__ = ("dist", "penalty", "transfers", "key", "prev", "edge")

    def __init__(self, dist, penalty, transfers, key, prev, edge):
        self.dist = dist              # real travelled distance (meters)
        self.penalty = penalty        # accumulated preference penalty (meters)
        self.transfers = transfers    # transfers so far
        self.key = key                # priority key according to the mode
        self.prev = prev              # predecessor state
        self.edge = edge              # edge used to reach this state


class ShortestPath:
    """Dijkstra's algorithm from a source station.

    Args:
        graph: the Graph to search.
        source: station number of the start station.
        config: PathfindingConfig (defaults to shortest-distance mode).

    Attributes:
        dist_to: station number -> real distance (meters) of the best label.
    """

    def __init__(self, graph, source, config=None):
        if source not in graph.adjacency_list:
            raise ValueError(f"Unknown source station number {source}")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self._labels = {}        # state -> _Label
        self._best_state = {}    # station number -> best settled state
        self._run()

    def _key(self, dist, penalty, transfers):
        """Priority key for a label, depending on the query mode."""
        cost = dist + penalty
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, cost)
        if mode == MODE_COMPREHENSIVE:
            return (cost + transfers * TRANSFER_PENALTY_M, dist)
        return (cost, dist)

    def _run(self):
        cap = self.config.max_transfers
        if cap is None:
            cap = DEFAULT_TRANSFER_CAP
        preferred = set(self.config.preferred_lines)

        start = (self.source, None, 0)
        start_key = self._key(0.0, 0.0, 0)
        self._labels[start] = _Label(0.0, 0.0, 0, start_key, None, None)

        pq = MinPQ()
        pq.insert(start_key, start)
        settled = set()

        while not pq.is_empty():
            key, state = pq.del_min()
            if state in settled:
                continue
            label = self._labels[state]
            if label.key != key:
                continue  # stale queue entry
            settled.add(state)

            node, line, transfers = state
            for edge in self.graph.neighbors(node):
                other = edge.other_end(node)
                if other == node:
                    continue
                new_transfers = transfers + (1 if line is not None and edge.line != line else 0)
                if new_transfers > cap:
                    continue
                new_dist = label.dist + edge.weight
                new_penalty = label.penalty
                if preferred and edge.line not in preferred:
                    new_penalty += PREFERENCE_PENALTY_M
                new_state = (other, edge.line, new_transfers)
                new_key = self._key(new_dist, new_penalty, new_transfers)
                old = self._labels.get(new_state)
                if old is None or new_key < old.key:
                    self._labels[new_state] = _Label(new_dist, new_penalty, new_transfers,
                                                     new_key, state, edge)
                    pq.insert(new_key, new_state)

        # Choose the best final label for every reachable station.
        for state in settled:
            node = state[0]
            current = self._best_state.get(node)
            if current is None or self._labels[state].key < self._labels[current].key:
                self._best_state[node] = state
        self.dist_to = {node: self._labels[state].dist
                        for node, state in self._best_state.items()}

    def has_path_to(self, target):
        """Return True if the target station is reachable under the configuration."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return (station numbers, edges) from source to target.

        Returns ([], []) if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        nodes = []
        edges = []
        while state is not None:
            label = self._labels[state]
            nodes.append(state[0])
            if label.edge is not None:
                edges.append(label.edge)
            state = label.prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to target (0 if unreachable)."""
        if target not in self._best_state:
            return 0
        return self._labels[self._best_state[target]].transfers
