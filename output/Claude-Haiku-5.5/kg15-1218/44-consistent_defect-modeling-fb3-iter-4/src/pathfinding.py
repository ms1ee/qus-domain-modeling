"""Shortest path computation (Dijkstra's algorithm) over the subway graph.

Three query modes are supported:
  * shortest_distance - minimise total distance in meters;
  * least_transfer    - minimise the number of line changes, then distance;
  * comprehensive     - minimise distance plus a penalty per transfer.

Dijkstra runs over states (station number, line used to arrive). This is what
allows the algorithm to count transfers exactly: a transfer happens when the
next edge is on a different line from the arriving line.
"""

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# One transfer is roughly 5 minutes; at about 1.5 minutes per km this is ~3.33 km.
TRANSFER_PENALTY_METERS = 3333.0
# Soft penalty applied to edges on lines that are not in the preferred list.
LINE_PREFERENCE_PENALTY_METERS = 500.0


class MinPQ:
    """Binary min-heap priority queue used by Dijkstra's algorithm.

    Items are stored as (key, value). Keys are compared with '<'; ties are
    broken by insertion order so that values are never compared.
    """

    def __init__(self):
        self._heap = []   # list of (key, seq, value)
        self._seq = 0

    def __len__(self):
        return len(self._heap)

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    def insert(self, key, value):
        """Insert a value with the given priority key."""
        self._heap.append((key, self._seq, value))
        self._seq += 1
        self._sift_up(len(self._heap) - 1)

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def del_min(self):
        """Remove and return (key, value) with the smallest key."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sift_down(0)
        return top[0], top[2]

    def _less(self, i, j):
        a = self._heap[i]
        b = self._heap[j]
        return (a[0], a[1]) < (b[0], b[1])

    def _swap(self, i, j):
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]

    def _sift_up(self, k):
        while k > 0:
            parent = (k - 1) // 2
            if not self._less(k, parent):
                break
            self._swap(k, parent)
            k = parent

    def _sift_down(self, k):
        n = len(self._heap)
        while True:
            left = 2 * k + 1
            right = left + 1
            smallest = k
            if left < n and self._less(left, smallest):
                smallest = left
            if right < n and self._less(right, smallest):
                smallest = right
            if smallest == k:
                break
            self._swap(k, smallest)
            k = smallest


class PathfindingConfig:
    """Configuration of a path query."""

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        """Create a configuration.

        Args:
            mode: One of VALID_MODES.
            max_transfers: Maximum allowed number of transfers, or None for no limit.
            preferred_lines: Optional list of preferred line names.

        Raises:
            ValueError: If mode or max_transfers is invalid.
        """
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class _Label:
    """Best known label for a search state."""

    __slots__ = ("cost", "distance", "transfers", "line")

    def __init__(self, cost, distance, transfers, line):
        self.cost = cost              # lexicographic (primary, secondary) cost tuple
        self.distance = distance      # true accumulated distance in meters
        self.transfers = transfers    # accumulated number of transfers
        self.line = line              # line of the last edge (None at the source)


class ShortestPath:
    """Dijkstra-based path search from one source station.

    After construction, `dist_to` maps every reached station number to the
    true distance (meters) of the chosen path to it.
    """

    def __init__(self, graph, source, config=None):
        """Run the search.

        Args:
            graph: A models.Graph instance.
            source: Station number of the starting station.
            config: Optional PathfindingConfig (defaults to shortest distance).

        Raises:
            ValueError: If the source station is not in the graph.
        """
        if not graph.has_vertex(source):
            raise ValueError(f"Source station {source} is not in the graph")
        self._graph = graph
        self._source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self._transfers = {}
        self._best_state = {}   # station number -> best (station, line) state
        self._labels = {}       # state -> _Label
        self._parents = {}      # state -> (previous state, edge)
        self._start_state = (source, None)
        self._run()

    # ----- search ---------------------------------------------------------
    def _run(self):
        start_label = _Label((0.0, 0.0), 0.0, 0, None)
        self._labels[self._start_state] = start_label
        pq = MinPQ()
        pq.insert(start_label.cost, self._start_state)
        settled = set()

        max_transfers = self.config.max_transfers
        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            label = self._labels[state]
            station = state[0]

            # The first settled state of a station is its best state.
            if station not in self._best_state:
                self._best_state[station] = state
                self.dist_to[station] = label.distance
                self._transfers[station] = label.transfers

            for edge in self._graph.adjacent(station):
                is_transfer = label.line is not None and edge.line != label.line
                transfers = label.transfers + (1 if is_transfer else 0)
                if max_transfers is not None and transfers > max_transfers:
                    continue
                new_label = self._relax(label, edge, is_transfer, transfers)
                next_state = (edge.dest, edge.line)
                if next_state in settled:
                    continue
                old = self._labels.get(next_state)
                if old is None or new_label.cost < old.cost:
                    self._labels[next_state] = new_label
                    self._parents[next_state] = (state, edge)
                    pq.insert(new_label.cost, next_state)

    def _preference_penalty(self, edge):
        preferred = self.config.preferred_lines
        if preferred and edge.line not in preferred:
            return LINE_PREFERENCE_PENALTY_METERS
        return 0.0

    def _relax(self, label, edge, is_transfer, transfers):
        """Compute the label reached by traversing edge from label's state."""
        penalty = self._preference_penalty(edge)
        distance = label.distance + edge.weight
        mode = self.config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            cost = (label.cost[0] + edge.weight + penalty, 0.0)
        elif mode == MODE_LEAST_TRANSFER:
            cost = (float(transfers), label.cost[1] + edge.weight + penalty)
        else:  # MODE_COMPREHENSIVE
            extra = TRANSFER_PENALTY_METERS if is_transfer else 0.0
            cost = (label.cost[0] + edge.weight + penalty + extra, float(transfers))
        return _Label(cost, distance, transfers, edge.line)

    # ----- queries --------------------------------------------------------
    def has_path_to(self, target):
        """Return True if the target station is reachable from the source."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the path from the source to the target (travel order).

        The station list starts with the source and ends with the target.
        edges[i] is the edge travelling from stations[i] to stations[i + 1].

        Returns:
            tuple: (list of station numbers source -> target,
                    list of Edge objects in the same order).
            Both lists are empty if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        stations = [state[0]]
        edges = []
        # Backtrack from the target through parent pointers.
        while state != self._start_state:
            previous, edge = self._parents[state]
            edges.append(edge)
            stations.append(previous[0])
            state = previous
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to target.

        Raises:
            ValueError: If the target is unreachable.
        """
        if target not in self._transfers:
            raise ValueError(f"No path to station {target}")
        return self._transfers[target]
