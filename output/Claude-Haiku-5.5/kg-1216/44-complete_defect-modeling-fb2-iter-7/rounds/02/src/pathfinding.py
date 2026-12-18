"""Shortest-path computation on the subway graph.

Provides:
    * ``MinPQ``            - indexed binary min-heap used as Dijkstra's priority queue.
    * ``PathfindingConfig`` - query configuration (mode, transfer limit, line preference).
    * ``ShortestPath``     - Dijkstra's algorithm over (station, line) states.

Search states are pairs ``(station number, line of the arriving edge)`` so the
number of line transfers can be tracked exactly. Costs are compared as tuples,
which lets each query mode define its own optimisation objective.
"""

# Query modes -----------------------------------------------------------------
MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Penalties used by the cost function (expressed in meters of equivalent cost).
TRANSFER_PENALTY_METERS = 1000.0     # cost added per line transfer (comprehensive mode)
PREFERENCE_PENALTY_METERS = 500.0    # cost added per segment off the preferred lines


class MinPQ:
    """Indexed binary min-heap priority queue.

    Items are unique and hashable. ``decrease_key`` runs in O(log n) because
    the position of every item is tracked. Priorities may be any comparable
    values, including tuples.
    """

    def __init__(self):
        self._items = []      # heap-ordered items
        self._priorities = [] # priority of the item at the same position
        self._index = {}      # item -> position in the heap

    def __len__(self):
        return len(self._items)

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._items

    def size(self):
        """Return the number of items in the queue."""
        return len(self._items)

    def contains(self, item):
        """Return True if the item is currently queued."""
        return item in self._index

    def priority_of(self, item):
        """Return the priority of a queued item."""
        return self._priorities[self._index[item]]

    def insert(self, item, priority):
        """Insert a new item with the given priority."""
        if item in self._index:
            raise ValueError(f"Item already in queue: {item!r}")
        self._items.append(item)
        self._priorities.append(priority)
        self._index[item] = len(self._items) - 1
        self._swim(len(self._items) - 1)

    def decrease_key(self, item, priority):
        """Lower the priority of a queued item."""
        pos = self._index[item]
        if priority > self._priorities[pos]:
            raise ValueError("New priority is larger than the current priority")
        self._priorities[pos] = priority
        self._swim(pos)

    def insert_or_decrease(self, item, priority):
        """Insert the item, or lower its priority if it is already queued and the new one is smaller."""
        if item in self._index:
            if priority < self._priorities[self._index[item]]:
                self.decrease_key(item, priority)
        else:
            self.insert(item, priority)

    def min_item(self):
        """Return the item with the smallest priority without removing it."""
        if not self._items:
            raise IndexError("Priority queue is empty")
        return self._items[0]

    def del_min(self):
        """Remove and return the item with the smallest priority."""
        if not self._items:
            raise IndexError("Priority queue is empty")
        top = self._items[0]
        last = len(self._items) - 1
        self._swap(0, last)
        self._items.pop()
        self._priorities.pop()
        del self._index[top]
        if self._items:
            self._sink(0)
        return top

    # Heap helpers ----------------------------------------------------------
    def _less(self, i, j):
        return self._priorities[i] < self._priorities[j]

    def _swap(self, i, j):
        if i == j:
            return
        self._items[i], self._items[j] = self._items[j], self._items[i]
        self._priorities[i], self._priorities[j] = self._priorities[j], self._priorities[i]
        self._index[self._items[i]] = i
        self._index[self._items[j]] = j

    def _swim(self, k):
        while k > 0:
            parent = (k - 1) // 2
            if not self._less(k, parent):
                break
            self._swap(k, parent)
            k = parent

    def _sink(self, k):
        n = len(self._items)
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


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum allowed number of line transfers, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])

    def validate(self):
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in VALID_MODES:
            raise ValueError(
                f"Unsupported mode {self.mode!r}; choose from {', '.join(VALID_MODES)}"
            )
        if self.max_transfers is not None:
            if isinstance(self.max_transfers, bool) or not isinstance(self.max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if self.max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        if not all(isinstance(line, str) for line in self.preferred_lines):
            raise ValueError("preferred_lines must contain only strings")


class _Label:
    """Best known cost and bookkeeping for one search state."""

    __slots__ = ("cost", "distance", "transfers", "nonpreferred")

    def __init__(self, cost, distance, transfers, nonpreferred):
        self.cost = cost
        self.distance = distance
        self.transfers = transfers
        self.nonpreferred = nonpreferred


class ShortestPath:
    """Dijkstra's shortest-path search from one source station.

    Attributes:
        dist_to: Mapping of station number to the actual travelled distance
            (meters) of the best path found to that station.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Unknown source station number: {source!r}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.config.validate()

        self.dist_to = {}
        self._labels = {}        # (station, line) -> _Label
        self._edge_to = {}       # (station, line) -> (previous state, edge)
        self._best_state = {}    # station -> best (station, line) state
        self._transfers_to = {}  # station -> transfers on the best path
        self._run()

    def _cost(self, distance, transfers, nonpreferred):
        """Build the comparable cost tuple for the configured mode.

        Each component is non-decreasing along any extension of a path, which
        keeps Dijkstra's algorithm correct for every mode.
        """
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, distance, nonpreferred)
        if mode == MODE_COMPREHENSIVE:
            primary = (
                distance
                + transfers * TRANSFER_PENALTY_METERS
                + nonpreferred * PREFERENCE_PENALTY_METERS
            )
            return (primary, transfers, nonpreferred)
        # shortest_distance: distance first, preferences and transfers as tie-breakers
        return (distance, nonpreferred, transfers)

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line) states."""
        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        start = (self.source, None)
        self._labels[start] = _Label(self._cost(0.0, 0, 0), 0.0, 0, 0)

        pq = MinPQ()
        pq.insert(start, self._labels[start].cost)
        settled = set()

        while not pq.is_empty():
            state = pq.del_min()
            settled.add(state)
            node, line_in = state
            label = self._labels[state]

            for edge in self.graph.adj(node):
                transfer = 1 if (line_in is not None and edge.line != line_in) else 0
                new_transfers = label.transfers + transfer
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                nxt = (edge.dest, edge.line)
                if nxt in settled:
                    continue

                new_distance = label.distance + edge.weight
                off_preference = 1 if (preferred and edge.line not in preferred) else 0
                new_nonpreferred = label.nonpreferred + off_preference
                cost = self._cost(new_distance, new_transfers, new_nonpreferred)

                current = self._labels.get(nxt)
                if current is None or cost < current.cost:
                    self._labels[nxt] = _Label(cost, new_distance, new_transfers, new_nonpreferred)
                    self._edge_to[nxt] = (state, edge)
                    pq.insert_or_decrease(nxt, cost)

        # Select the best state for every station (it may be reached on several lines).
        best = {}
        for state, label in self._labels.items():
            station = state[0]
            if station not in best or label.cost < self._labels[best[station]].cost:
                best[station] = state
        self._best_state = best
        for station, state in best.items():
            self.dist_to[station] = self._labels[state].distance
            self._transfers_to[station] = self._labels[state].transfers

    def has_path(self, target):
        """Return True if the target station is reachable within the constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the complete path from the source to the target.

        Returns:
            tuple: ``(station_numbers, edges)`` where ``station_numbers`` lists the
            stations in order from source to target and ``edges`` lists the edges
            between consecutive stations. If the target is unreachable, both
            lists are empty.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        stations = []
        edges = []
        while True:
            stations.append(state[0])
            if state not in self._edge_to:
                break
            previous, edge = self._edge_to[state]
            edges.append(edge)
            state = previous
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line transfers on the best path to the target.

        Returns 0 if the target is unreachable; use ``has_path`` to distinguish.
        """
        return self._transfers_to.get(target, 0)
