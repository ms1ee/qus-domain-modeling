"""Shortest-path search over the subway network (Dijkstra with a binary heap)."""

from models import Edge, normalize_line_name

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Upper bound on transfers when no explicit limit is configured (keeps search finite).
DEFAULT_TRANSFER_CAP = 10
# Cost (in meters) of one line change in comprehensive mode.
TRANSFER_PENALTY_M = 1000.0
# Tiny cost of a line change in shortest-distance mode (tie-breaking only).
TRANSFER_EPSILON_M = 0.001
# Cost of one line change in least-transfer mode (dominates distance).
LEAST_TRANSFER_WEIGHT_M = 1e9
# Extra cost (meters) of riding an edge that is not on a preferred line.
LINE_PREFERENCE_PENALTY_M = 300.0


class MinPQ:
    """Indexed binary min-heap priority queue.

    Items are unique hashable objects with a comparable key. ``insert``,
    ``decrease_key``, ``del_min`` run in O(log n) time.
    """

    def __init__(self):
        self._items = []
        self._keys = []
        self._index = {}  # item -> position in the heap arrays

    def __len__(self):
        return len(self._items)

    def __contains__(self, item):
        return item in self._index

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._items

    def min_item(self):
        """Return the item with the smallest key without removing it."""
        if not self._items:
            raise IndexError("priority queue is empty")
        return self._items[0]

    def min_key(self):
        """Return the smallest key in the queue."""
        if not self._keys:
            raise IndexError("priority queue is empty")
        return self._keys[0]

    def insert(self, item, key):
        """Insert a new item with the given key."""
        if item in self._index:
            raise ValueError(f"{item!r} is already in the queue")
        self._items.append(item)
        self._keys.append(key)
        pos = len(self._items) - 1
        self._index[item] = pos
        self._swim(pos)

    def decrease_key(self, item, key):
        """Lower the key of an item that is already in the queue."""
        pos = self._index.get(item)
        if pos is None:
            raise KeyError(f"{item!r} is not in the queue")
        if key > self._keys[pos]:
            raise ValueError("new key is larger than the current key")
        self._keys[pos] = key
        self._swim(pos)

    def push_or_decrease(self, item, key):
        """Insert the item, or lower its key if it is already queued with a larger key."""
        pos = self._index.get(item)
        if pos is None:
            self.insert(item, key)
        elif key < self._keys[pos]:
            self._keys[pos] = key
            self._swim(pos)

    def del_min(self):
        """Remove and return the (item, key) pair with the smallest key."""
        if not self._items:
            raise IndexError("priority queue is empty")
        item = self._items[0]
        key = self._keys[0]
        last = len(self._items) - 1
        self._swap(0, last)
        self._items.pop()
        self._keys.pop()
        del self._index[item]
        if self._items:
            self._sink(0)
        return item, key

    def _less(self, i, j):
        return self._keys[i] < self._keys[j]

    def _swap(self, i, j):
        self._items[i], self._items[j] = self._items[j], self._items[i]
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._index[self._items[i]] = i
        self._index[self._items[j]] = j

    def _swim(self, k):
        while k > 0:
            parent = (k - 1) // 2
            if self._less(k, parent):
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sink(self, k):
        n = len(self._items)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._less(child + 1, child):
                child += 1
            if self._less(child, k):
                self._swap(k, child)
                k = child
            else:
                break


class PathfindingConfig:
    """Options that control path search.

    Attributes:
        mode: one of "shortest_distance", "least_transfer", "comprehensive".
        max_transfers: maximum number of line changes allowed, or None for no limit.
        preferred_lines: list of line names that are preferred (empty = no preference).
    """

    def __init__(self, mode=MODE_COMPREHENSIVE, max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []
        self.validate()

    def validate(self):
        """Raise ValueError if any option is invalid."""
        if self.mode not in VALID_MODES:
            raise ValueError(f"unknown mode {self.mode!r}; expected one of {', '.join(VALID_MODES)}")
        if self.max_transfers is not None:
            if isinstance(self.max_transfers, bool) or not isinstance(self.max_transfers, int) \
                    or self.max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")

    def is_preferred(self, line):
        """Return True if ``line`` is acceptable under the line preference."""
        if not self.preferred_lines:
            return True
        wanted = {normalize_line_name(line_name) for line_name in self.preferred_lines}
        return normalize_line_name(line) in wanted


class ShortestPath:
    """Dijkstra search from a source station over (station, line, transfers) states.

    A state is the rider's position: the station, the line currently being
    ridden, and the number of transfers so far. Riding an edge keeps the
    line; changing lines at a station creates a transfer state.

    Attributes:
        dist_to: dict station number -> travelled distance (meters) of the
            best path found to that station.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"unknown source station number {source!r}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.config.validate()
        self.dist_to = {}
        self._state_cost = {}      # state -> priority cost
        self._state_dist = {}      # state -> travelled distance (meters)
        self._edge_to = {}         # state -> (previous state, edge used)
        self._best_state = {}      # station number -> best state reaching it
        self._settled = set()
        self._lines_at = {}        # station number -> sorted list of lines
        self._preferred = {normalize_line_name(name) for name in self.config.preferred_lines}
        self._limit = (
            self.config.max_transfers
            if self.config.max_transfers is not None
            else DEFAULT_TRANSFER_CAP
        )
        for vertex in graph.vertices():
            self._lines_at[vertex] = sorted({edge.line for edge in graph.adj(vertex)})
        self._run()

    # ------------------------------------------------------------ search
    def _run(self):
        pq = MinPQ()
        for line in self._lines_at.get(self.source, []):
            state = (self.source, line, 0)
            self._state_cost[state] = 0.0
            self._state_dist[state] = 0
            self._edge_to[state] = (None, None)
            pq.insert(state, 0.0)

        while not pq.is_empty():
            state, cost = pq.del_min()
            self._settled.add(state)
            node, line, transfers = state
            base_dist = self._state_dist[state]
            if node not in self._best_state:
                self._best_state[node] = state
                self.dist_to[node] = base_dist

            # Keep riding the current line.
            for edge in self.graph.adj(node):
                if edge.line != line:
                    continue
                nxt = edge.other(node)
                self._relax(
                    pq, state, (nxt, line, transfers),
                    cost + self._edge_cost(edge), base_dist + edge.distance, edge,
                )

            # Change to another line at this station.
            if transfers < self._limit:
                for other in self._lines_at.get(node, []):
                    if other == line:
                        continue
                    self._relax(
                        pq, state, (node, other, transfers + 1),
                        cost + self._transfer_cost(), base_dist,
                        Edge(node, node, 0, other),
                    )

    def _relax(self, pq, prev, new_state, new_cost, new_dist, edge):
        if new_state in self._settled:
            return
        old = self._state_cost.get(new_state)
        if old is not None and new_cost >= old:
            return
        self._state_cost[new_state] = new_cost
        self._state_dist[new_state] = new_dist
        self._edge_to[new_state] = (prev, edge)
        pq.push_or_decrease(new_state, new_cost)

    def _edge_cost(self, edge):
        cost = float(edge.distance)
        if self._preferred and normalize_line_name(edge.line) not in self._preferred:
            cost += LINE_PREFERENCE_PENALTY_M
        return cost

    def _transfer_cost(self):
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return LEAST_TRANSFER_WEIGHT_M
        if mode == MODE_COMPREHENSIVE:
            return TRANSFER_PENALTY_M
        return TRANSFER_EPSILON_M

    # ------------------------------------------------------------ queries
    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the configured constraints."""
        return target in self._best_state

    def distance_to(self, target):
        """Return the travelled distance (meters) to ``target``, or infinity if unreachable."""
        if target not in self._best_state:
            return float("inf")
        return self.dist_to[target]

    def get_transfer_count(self, target):
        """Return the number of line changes on the best path to ``target``.

        Returns -1 if the target is unreachable.
        """
        state = self._best_state.get(target)
        if state is None:
            return -1
        return state[2]

    def path_with_edges(self, target):
        """Return the best path to ``target`` as (station numbers, edges).

        The station list starts with the source and ends with the target.
        ``edges[i]`` connects ``stations[i]`` and ``stations[i+1]``. Transfer
        edges have source == dest, distance 0 and ``line`` set to the new line,
        so an interchange station appears twice in the station list.

        Returns ([], []) if the target is unreachable.
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []
        stations = []
        edges = []
        while True:
            stations.append(state[0])
            prev, edge = self._edge_to[state]
            if prev is None:
                break
            edges.append(edge)
            state = prev
        stations.reverse()
        edges.reverse()
        return stations, edges
