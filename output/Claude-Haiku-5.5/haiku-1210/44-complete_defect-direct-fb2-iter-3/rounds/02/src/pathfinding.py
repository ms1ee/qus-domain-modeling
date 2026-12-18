"""Shortest-path computation for the subway network.

Implements Dijkstra's algorithm with a binary-heap priority queue
(``MinPQ``), giving O((V + E) log V) behaviour. The search runs over
``(station, line)`` states so that line changes (transfers) can be counted,
limited and penalised. Path backtracking reconstructs the complete station
sequence and the traversed edges.
"""

TRANSFER_PENALTY_METERS = 500
LINE_PREFERENCE_PENALTY_METERS = 300
VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum number of allowed transfers, or None for no limit.
        preferred_lines: List of line names that are preferred. Travelling on a
            non-preferred line incurs a penalty in the cost function only; it
            never changes the reported real distance.
    """

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(
                f"Unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}"
            )
        if max_transfers is not None:
            if (
                isinstance(max_transfers, bool)
                or not isinstance(max_transfers, int)
                or max_transfers < 0
            ):
                raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []


class MinPQ:
    """Binary min-heap priority queue.

    Entries are stored as ``(priority, sequence, item)`` so that equal
    priorities are broken by insertion order and items are never compared.
    """

    def __init__(self):
        self._heap = []
        self._seq = 0

    def __len__(self):
        return len(self._heap)

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    def insert(self, priority, item):
        """Insert an item with the given priority."""
        self._heap.append((priority, self._seq, item))
        self._seq += 1
        self._sift_up(len(self._heap) - 1)

    def min(self):
        """Return ``(priority, item)`` of the smallest entry without removing it."""
        if not self._heap:
            raise IndexError("min() called on an empty priority queue")
        priority, _, item = self._heap[0]
        return priority, item

    def del_min(self):
        """Remove and return ``(priority, item)`` of the smallest entry."""
        if not self._heap:
            raise IndexError("del_min() called on an empty priority queue")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sift_down(0)
        return top[0], top[2]

    def _sift_up(self, k):
        heap = self._heap
        while k > 0:
            parent = (k - 1) // 2
            if heap[k][:2] < heap[parent][:2]:
                heap[k], heap[parent] = heap[parent], heap[k]
                k = parent
            else:
                break

    def _sift_down(self, k):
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


class _Label:
    """Best known information for one search state."""

    __slots__ = ("cost", "weighted", "distance", "transfers", "prev", "edge")

    def __init__(self, cost, weighted, distance, transfers, prev, edge):
        self.cost = cost
        self.weighted = weighted
        self.distance = distance
        self.transfers = transfers
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Dijkstra-based optimal path computation from a single source station.

    Attributes:
        dist_to: Mapping of reachable station number to the real travelled
            distance (meters) of the chosen path.
        source: Source station number.
        config: The ``PathfindingConfig`` in use.
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._labels = {}
        self._best_state = {}
        self._run()

    def _cost(self, weighted, transfers, distance):
        """Return the lexicographic cost tuple of a label for the current mode."""
        mode = self.config.mode
        if mode == "least_transfer":
            return (transfers, weighted)
        if mode == "comprehensive":
            return (weighted + TRANSFER_PENALTY_METERS * transfers, distance)
        return (weighted, transfers)

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line) states."""
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)
        start_state = (self.source, None)
        self._labels[start_state] = _Label((0, 0), 0, 0, 0, None, None)

        pq = MinPQ()
        pq.insert((0, 0), start_state)
        settled = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            node, line = state
            label = self._labels[state]

            for edge in self.graph.adj(node):
                transfers = label.transfers
                if line is not None and edge.line != line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue
                new_state = (edge.dest, edge.line)
                if new_state in settled:
                    continue
                distance = label.distance + edge.distance
                penalty = (
                    LINE_PREFERENCE_PENALTY_METERS
                    if preferred and edge.line not in preferred
                    else 0
                )
                weighted = label.weighted + edge.distance + penalty
                cost = self._cost(weighted, transfers, distance)
                old = self._labels.get(new_state)
                if old is None or cost < old.cost:
                    self._labels[new_state] = _Label(
                        cost, weighted, distance, transfers, state, edge
                    )
                    pq.insert(cost, new_state)

        self._select_best_states()

    def _select_best_states(self):
        """Pick the cheapest state for each reachable station."""
        for state, label in self._labels.items():
            node = state[0]
            current = self._best_state.get(node)
            if current is None or label.cost < self._labels[current].cost:
                self._best_state[node] = state
        for node, state in self._best_state.items():
            self.dist_to[node] = self._labels[state].distance

    def has_path_to(self, target):
        """Return True if ``target`` is reachable from the source under the constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Reconstruct the path from the source to ``target``.

        Returns:
            tuple: ``(stations, edges)`` where ``stations`` is the ordered list of
            station numbers from source to target and ``edges`` is the list of
            ``Edge`` objects traversed. Both are empty if the target is unreachable.
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []
        stations = []
        edges = []
        current = state
        while current is not None:
            label = self._labels[current]
            stations.append(current[0])
            if label.edge is not None:
                edges.append(label.edge)
            current = label.prev
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the chosen path to ``target``.

        Returns 0 if the target is unreachable.
        """
        state = self._best_state.get(target)
        if state is None:
            return 0
        return self._labels[state].transfers
