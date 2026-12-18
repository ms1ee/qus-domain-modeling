"""Path calculation: priority queue, Dijkstra shortest-path search and path queries.

The search runs over states (station number, line of arrival). Tracking the
arrival line lets the algorithm count transfers exactly, which is needed for
the minimum-transfer and comprehensive modes and for the max-transfer limit.

Query modes:
    shortest_distance: minimise total distance (meters).
    least_transfer:    minimise number of transfers, then distance.
    comprehensive:     minimise distance + TRANSFER_PENALTY * transfers.
"""

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Extra cost (meters) added for each edge that is not on a preferred line.
LINE_PREFERENCE_PENALTY = 500
# Composite-score cost (meters equivalent) of each transfer in comprehensive mode.
TRANSFER_PENALTY = 3000


class MinPQ:
    """Min priority queue implemented as a binary heap.

    Insert and delete-min run in O(log n); the minimum is available in O(1).
    Keys must be mutually comparable (tuples of numbers are used here).
    """

    def __init__(self):
        self._keys = []
        self._items = []

    def __len__(self):
        return len(self._keys)

    def is_empty(self):
        """Return True if the queue holds no elements."""
        return not self._keys

    def insert(self, key, item):
        """Insert ``item`` with priority ``key``."""
        self._keys.append(key)
        self._items.append(item)
        self._sift_up(len(self._keys) - 1)

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._keys:
            raise IndexError("priority queue is empty")
        return self._keys[0]

    def del_min(self):
        """Remove and return the (key, item) pair with the smallest key."""
        if not self._keys:
            raise IndexError("priority queue is empty")
        key, item = self._keys[0], self._items[0]
        last_key = self._keys.pop()
        last_item = self._items.pop()
        if self._keys:
            self._keys[0] = last_key
            self._items[0] = last_item
            self._sift_down(0)
        return key, item

    def _swap(self, i, j):
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._items[i], self._items[j] = self._items[j], self._items[i]

    def _sift_up(self, k):
        while k > 0:
            parent = (k - 1) // 2
            if self._keys[k] < self._keys[parent]:
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sift_down(self, k):
        n = len(self._keys)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._keys[child + 1] < self._keys[child]:
                child += 1
            if self._keys[child] < self._keys[k]:
                self._swap(k, child)
                k = child
            else:
                break


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: List of line names that are preferred.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None,
                 preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []

    def validate(self):
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in VALID_MODES:
            raise ValueError(
                f"unknown mode '{self.mode}', expected one of {', '.join(VALID_MODES)}")
        if self.max_transfers is not None:
            if isinstance(self.max_transfers, bool) or \
                    not isinstance(self.max_transfers, int) or self.max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer or None")


class ShortestPath:
    """Dijkstra-based optimal path search from one source station.

    Attributes:
        dist_to: dict mapping station number -> real travelled distance (meters)
            of the optimal path found for that station.
    """

    def __init__(self, graph, source, config=None):
        self._graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.config.validate()
        if not graph.has_node(source):
            raise ValueError(f"source station {source} is not in the graph")

        self.dist_to = {}
        self._best_state = {}      # station number -> best settled state
        self._state_cost = {}      # state -> priority tuple
        self._state_dist = {}      # state -> real distance (meters)
        self._state_score = {}     # state -> distance plus penalties
        self._state_transfers = {}  # state -> transfer count
        self._edge_to = {}         # state -> (previous state, edge)
        self._start = (source, None)
        self._run()

    def _priority(self, score, transfers):
        """Build the priority tuple for a state according to the query mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, score)
        if mode == MODE_COMPREHENSIVE:
            return (score + transfers * TRANSFER_PENALTY,)
        return (score,)

    def _run(self):
        start = self._start
        self._state_cost[start] = self._priority(0, 0)
        self._state_dist[start] = 0
        self._state_score[start] = 0
        self._state_transfers[start] = 0

        pq = MinPQ()
        pq.insert(self._state_cost[start], start)
        settled = set()
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            node, line = state
            dist = self._state_dist[state]
            score = self._state_score[state]
            transfers = self._state_transfers[state]

            # The first settled state of a station is its optimal state.
            if node not in self._best_state:
                self._best_state[node] = state
                self.dist_to[node] = dist

            for edge in self._graph.adjacent(node):
                nxt = edge.other(node)
                switch = line is not None and edge.line != line
                new_transfers = transfers + (1 if switch else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                penalty = 0
                if preferred and edge.line not in preferred:
                    penalty = LINE_PREFERENCE_PENALTY
                new_state = (nxt, edge.line)
                if new_state in settled:
                    continue
                new_score = score + edge.weight + penalty
                new_cost = self._priority(new_score, new_transfers)
                old_cost = self._state_cost.get(new_state)
                if old_cost is not None and old_cost <= new_cost:
                    continue
                self._state_cost[new_state] = new_cost
                self._state_dist[new_state] = dist + edge.weight
                self._state_score[new_state] = new_score
                self._state_transfers[new_state] = new_transfers
                self._edge_to[new_state] = (state, edge)
                pq.insert(new_cost, new_state)

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the configuration."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the optimal path to ``target``.

        Returns:
            (list of station numbers from source to target, list of Edge in
            the same order). Both lists are empty if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        nodes = [target]
        edges = []
        while state != self._start:
            prev, edge = self._edge_to[state]
            edges.append(edge)
            nodes.append(prev[0])
            state = prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes along the optimal path to ``target``.

        Returns 0 if the target is unreachable.
        """
        _, edges = self.path_with_edges(target)
        return sum(1 for prev, nxt in zip(edges, edges[1:]) if prev.line != nxt.line)


def find_path(graph, source, target, mode=MODE_SHORTEST_DISTANCE,
              max_transfers=None, preferred_lines=None):
    """Compute a path with the given mode.

    Returns:
        (list of station numbers, list of Edge); both empty if unreachable.
    """
    config = PathfindingConfig(mode, max_transfers, preferred_lines)
    return ShortestPath(graph, source, config).path_with_edges(target)


def find_shortest_distance_path(graph, source, target, max_transfers=None,
                                preferred_lines=None):
    """Path minimising total distance."""
    return find_path(graph, source, target, MODE_SHORTEST_DISTANCE,
                     max_transfers, preferred_lines)


def find_least_transfer_path(graph, source, target, max_transfers=None,
                             preferred_lines=None):
    """Path minimising the number of transfers (distance breaks ties)."""
    return find_path(graph, source, target, MODE_LEAST_TRANSFER,
                     max_transfers, preferred_lines)


def find_comprehensive_path(graph, source, target, max_transfers=None,
                            preferred_lines=None):
    """Path minimising a composite of distance and transfers."""
    return find_path(graph, source, target, MODE_COMPREHENSIVE,
                     max_transfers, preferred_lines)
