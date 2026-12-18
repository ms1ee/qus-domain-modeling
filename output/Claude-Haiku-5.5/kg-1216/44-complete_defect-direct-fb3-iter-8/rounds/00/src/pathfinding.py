"""
Path calculation for the Beijing Subway network.

Implements Dijkstra's shortest path algorithm with a binary-heap priority
queue (``MinPQ``), giving O((V + E) log V) running time. The search runs over
states ``(station_number, line_used_to_arrive)`` so that line changes (transfers)
can be counted, limited and penalised. This also correctly handles multi-line
interchange stations, which appear once in the graph but are served by several
lines.
"""

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance (meters) charged for every transfer in comprehensive mode.
TRANSFER_PENALTY_M = 500.0
# Equivalent distance (meters) charged for every edge outside the preferred lines.
NON_PREFERRED_PENALTY_M = 300.0


class PathfindingConfig:
    """
    Configuration of a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum number of transfers allowed, or None for no limit.
        preferred_lines: List of line names preferred by the passenger.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []
        self.validate()

    def validate(self):
        """
        Check the configuration values.

        Raises:
            ValueError: If the mode is unknown or max_transfers is invalid.
        """
        if self.mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{self.mode}', expected one of {', '.join(VALID_MODES)}")
        if self.max_transfers is not None:
            if isinstance(self.max_transfers, bool) or not isinstance(self.max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if self.max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")

    def __repr__(self):
        return (f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
                f"preferred_lines={self.preferred_lines!r})")


class MinPQ:
    """
    Minimum priority queue implemented as a binary heap.

    Items are stored with a comparable priority key; the item with the
    smallest key is removed first. Insert and delete-min run in O(log n).
    """

    def __init__(self):
        self._keys = []
        self._items = []

    def __len__(self):
        return len(self._keys)

    def size(self):
        """Return the number of stored items."""
        return len(self._keys)

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._keys

    def insert(self, key, item):
        """Insert an item with the given priority key."""
        self._keys.append(key)
        self._items.append(item)
        self._swim(len(self._keys) - 1)

    def min(self):
        """
        Return ``(key, item)`` with the smallest key without removing it.

        Raises:
            IndexError: If the queue is empty.
        """
        if self.is_empty():
            raise IndexError("Priority queue is empty")
        return self._keys[0], self._items[0]

    def del_min(self):
        """
        Remove and return ``(key, item)`` with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        if self.is_empty():
            raise IndexError("Priority queue is empty")
        key, item = self._keys[0], self._items[0]
        last = len(self._keys) - 1
        self._swap(0, last)
        self._keys.pop()
        self._items.pop()
        if self._keys:
            self._sink(0)
        return key, item

    def _less(self, i, j):
        return self._keys[i] < self._keys[j]

    def _swap(self, i, j):
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._items[i], self._items[j] = self._items[j], self._items[i]

    def _swim(self, k):
        while k > 0:
            parent = (k - 1) // 2
            if not self._less(k, parent):
                break
            self._swap(k, parent)
            k = parent

    def _sink(self, k):
        n = len(self._keys)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._less(child + 1, child):
                child += 1
            if not self._less(child, k):
                break
            self._swap(k, child)
            k = child


class _Label:
    """Best known label of a search state (station, arriving line)."""

    __slots__ = ("key", "distance", "transfers", "nonpref", "prev", "edge")

    def __init__(self, key, distance, transfers, nonpref, prev, edge):
        self.key = key              # comparable cost used by the priority queue
        self.distance = distance    # accumulated real distance in meters
        self.transfers = transfers  # accumulated number of line changes
        self.nonpref = nonpref      # accumulated edges outside preferred lines
        self.prev = prev            # previous state, None for the source
        self.edge = edge            # edge used to reach this state


class ShortestPath:
    """
    Single-source shortest path computed with Dijkstra's algorithm.

    Public results (keyed by station number):
        dist_to: Real travel distance in meters of the chosen path.
        edge_to: Last edge of the chosen path.
    """

    def __init__(self, graph, source, config=None):
        """
        Run the search.

        Args:
            graph: ``models.Graph`` instance.
            source: Station number of the starting station.
            config: ``PathfindingConfig``; defaults to shortest-distance mode.

        Raises:
            ValueError: If the source is not a vertex of the graph.
        """
        if not graph.has_vertex(source):
            raise ValueError(f"Source station {source} is not in the graph")
        self._graph = graph
        self._source = source
        self._config = config if config is not None else PathfindingConfig()
        self._labels = {}        # state -> _Label
        self._best_state = {}    # station number -> settled state
        self.dist_to = {}
        self.edge_to = {}
        self._transfers_to = {}
        self._run()

    # ----- core algorithm -------------------------------------------------
    def _cost_key(self, distance, transfers, nonpref):
        """Build the comparable priority key according to the query mode."""
        mode = self._config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, nonpref, distance)
        if mode == MODE_COMPREHENSIVE:
            return (distance + TRANSFER_PENALTY_M * transfers
                    + NON_PREFERRED_PENALTY_M * nonpref,)
        return (distance + NON_PREFERRED_PENALTY_M * nonpref,)

    def _run(self):
        config = self._config
        max_transfers = config.max_transfers
        preferred = set(config.preferred_lines)

        start_state = (self._source, None)
        self._labels[start_state] = _Label(self._cost_key(0.0, 0, 0), 0.0, 0, 0, None, None)

        pq = MinPQ()
        pq.insert(self._labels[start_state].key, start_state)
        settled = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            label = self._labels[state]
            node, line = state

            # The first settled state of a station is its optimal label.
            if node not in self._best_state:
                self._best_state[node] = state
                self.dist_to[node] = label.distance
                self.edge_to[node] = label.edge
                self._transfers_to[node] = label.transfers

            for edge in self._graph.adj(node):
                nxt = edge.other(node)
                transfers = label.transfers
                if line is not None and edge.line != line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue
                nonpref = label.nonpref
                if preferred and edge.line not in preferred:
                    nonpref += 1
                distance = label.distance + edge.weight
                new_state = (nxt, edge.line)
                if new_state in settled:
                    continue
                new_key = self._cost_key(distance, transfers, nonpref)
                old = self._labels.get(new_state)
                if old is None or new_key < old.key:
                    self._labels[new_state] = _Label(new_key, distance, transfers,
                                                     nonpref, state, edge)
                    pq.insert(new_key, new_state)

    # ----- queries --------------------------------------------------------
    @property
    def source(self):
        """Station number of the source."""
        return self._source

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the current configuration."""
        return target in self._best_state

    def distance_to(self, target):
        """Return the path distance in meters, or None if unreachable."""
        return self.dist_to.get(target)

    def path_with_edges(self, target):
        """
        Reconstruct the path from the source to ``target``.

        Returns:
            tuple: ``(stations, edges)`` where ``stations`` is the list of station
            numbers from source to target and ``edges`` the list of ``Edge``
            objects traversed between them. Both lists are empty when the
            target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        label = self._labels[state]
        stations = [target]
        edges = []
        while label.prev is not None:
            edges.append(label.edge)
            state = label.prev
            stations.append(state[0])
            label = self._labels[state]
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to ``target`` (0 if unreachable)."""
        return self._transfers_to.get(target, 0)
</parser_fix_placeholder>
