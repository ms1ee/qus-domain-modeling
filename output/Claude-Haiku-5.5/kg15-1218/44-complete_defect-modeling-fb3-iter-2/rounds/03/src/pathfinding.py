"""Path calculation: min-priority queue and Dijkstra-based shortest path search.

The search runs Dijkstra's algorithm over states. A state is
(station, arriving line, transfers so far). When no transfer limit is given,
the transfer count does not need to be part of the state identity, so the
state collapses to (station, arriving line). The priority queue is a binary
min-heap, giving O((V+E) log V) behaviour for the unconstrained case.
"""

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance (meters) added per transfer in comprehensive mode.
TRANSFER_PENALTY_M = 1000.0
# Penalty (meters) added for each edge that is not on a preferred line.
LINE_PREFERENCE_PENALTY_M = 3000.0


class PathNotFoundError(Exception):
    """Raised when no path satisfies the query constraints."""


class MinPQ:
    """Binary min-heap priority queue of (key, item) pairs.

    Keys are compared with the usual Python ordering (tuples supported).
    """

    def __init__(self):
        self._keys = []
        self._items = []

    def size(self):
        """Return the number of entries in the queue."""
        return len(self._keys)

    def __len__(self):
        return len(self._keys)

    def is_empty(self):
        """Return True if the queue holds no entries."""
        return not self._keys

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._keys:
            raise IndexError("priority queue is empty")
        return self._keys[0]

    def insert(self, key, item):
        """Insert an item with the given priority key."""
        self._keys.append(key)
        self._items.append(item)
        self._swim(len(self._keys) - 1)

    def del_min(self):
        """Remove and return the (key, item) pair with the smallest key."""
        if not self._keys:
            raise IndexError("priority queue is empty")
        min_key = self._keys[0]
        min_item = self._items[0]
        last_key = self._keys.pop()
        last_item = self._items.pop()
        if self._keys:
            self._keys[0] = last_key
            self._items[0] = last_item
            self._sink(0)
        return min_key, min_item

    def _swap(self, i, j):
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._items[i], self._items[j] = self._items[j], self._items[i]

    def _swim(self, k):
        while k > 0:
            parent = (k - 1) // 2
            if self._keys[k] < self._keys[parent]:
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sink(self, k):
        n = len(self._keys)
        while True:
            left = 2 * k + 1
            if left >= n:
                break
            smallest = left
            right = left + 1
            if right < n and self._keys[right] < self._keys[left]:
                smallest = right
            if self._keys[smallest] < self._keys[k]:
                self._swap(k, smallest)
                k = smallest
            else:
                break


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of MODES.
        max_transfers: Maximum number of transfers allowed, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])
        self.validate()

    def validate(self):
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in MODES:
            raise ValueError(f"unknown mode '{self.mode}', expected one of {', '.join(MODES)}")
        if self.max_transfers is not None:
            if not isinstance(self.max_transfers, int) or self.max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")


class ShortestPath:
    """Dijkstra-based optimal path computation from a single source station.

    Attributes:
        dist_to: dict mapping station number -> actual distance (meters) of the
            best path found to it.
        transfers_to: dict mapping station number -> number of transfers on that path.
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.mode = self.config.mode
        self.max_transfers = self.config.max_transfers
        self._preferred = set(self.config.preferred_lines)

        self.dist_to = {}
        self.transfers_to = {}
        self._state_cost = {}   # state -> priority key
        self._state_info = {}   # state -> (distance, preference penalty, transfers)
        self._edge_to = {}      # state -> (previous state, edge)
        self._best_state = {}   # station number -> settled state

        self._run()

    def _cost_key(self, distance, penalty, transfers):
        """Build the priority key for a state according to the query mode."""
        if self.mode == MODE_LEAST_TRANSFER:
            return (float(transfers), distance + penalty)
        if self.mode == MODE_COMPREHENSIVE:
            return (distance + penalty + transfers * TRANSFER_PENALTY_M,)
        return (distance + penalty,)

    def _run(self):
        """Execute Dijkstra's algorithm over station/line states."""
        # Transfers only need to be part of the state identity when a transfer
        # limit must be enforced exactly; otherwise dominance is preserved by
        # the (monotone) priority key alone.
        track_transfers = self.max_transfers is not None

        start = (self.source, None, 0)
        start_key = self._cost_key(0.0, 0.0, 0)
        self._state_cost[start] = start_key
        self._state_info[start] = (0.0, 0.0, 0)

        pq = MinPQ()
        pq.insert(start_key, start)
        settled = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)

            node, line, _ = state
            distance, penalty, transfers = self._state_info[state]
            if node not in self._best_state:
                self._best_state[node] = state
                self.dist_to[node] = distance
                self.transfers_to[node] = transfers

            for edge in self.graph.adjacent(node):
                nxt = edge.other_end(node)
                new_transfers = transfers
                if line is not None and edge.line != line:
                    new_transfers += 1
                if self.max_transfers is not None and new_transfers > self.max_transfers:
                    continue

                new_state = (nxt, edge.line, new_transfers if track_transfers else 0)
                if new_state in settled:
                    continue

                new_distance = distance + edge.distance
                new_penalty = penalty
                if self._preferred and edge.line not in self._preferred:
                    new_penalty += LINE_PREFERENCE_PENALTY_M

                new_key = self._cost_key(new_distance, new_penalty, new_transfers)
                old_key = self._state_cost.get(new_state)
                if old_key is None or new_key < old_key:
                    self._state_cost[new_state] = new_key
                    self._state_info[new_state] = (new_distance, new_penalty, new_transfers)
                    self._edge_to[new_state] = (state, edge)
                    pq.insert(new_key, new_state)

    def has_path(self, target):
        """Return True if ``target`` is reachable under the query constraints."""
        return target in self._best_state

    def get_transfer_count(self, target):
        """Return the number of line transfers on the computed path to ``target``."""
        return self.transfers_to.get(target, 0)

    def path_with_edges(self, target):
        """Reconstruct the path from the source to ``target``.

        Returns:
            (list of station numbers from source to target, list of Edge objects
            traversed). Both lists are empty if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        nodes = [state[0]]
        edges = []
        while state in self._edge_to:
            previous, edge = self._edge_to[state]
            edges.append(edge)
            nodes.append(previous[0])
            state = previous
        nodes.reverse()
        edges.reverse()
        return nodes, edges
