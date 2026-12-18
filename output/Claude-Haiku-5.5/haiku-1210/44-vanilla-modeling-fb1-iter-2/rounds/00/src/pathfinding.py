"""Path calculation: binary-heap priority queue and Dijkstra-based search.

The search runs Dijkstra's algorithm over the states ``(station, last_line)``
so that line changes (transfers) can be counted and limited exactly. Each
mode uses an additive cost in meter-equivalent units:

* ``shortest_distance``: cost = distance in meters.
* ``least_transfer``: cost = distance + a very large penalty per transfer,
  which makes the transfer count the primary criterion.
* ``comprehensive``: cost = distance + a penalty equivalent to about five
  minutes (~3.33 km) per transfer, balancing distance and transfers.

Preferred lines (soft preference): edges on non-preferred lines receive a
small extra cost when preferred lines are configured.
"""

from models import PathNotFoundError, normalize_name

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
SUPPORTED_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Penalty per transfer in meter-equivalents.
LEAST_TRANSFER_PENALTY_M = 1e9
COMPREHENSIVE_TRANSFER_PENALTY_M = 3333.0  # ~5 min at 1.5 min/km
# Soft penalty for riding a non-preferred line when preferences are set.
NON_PREFERRED_LINE_PENALTY_M = 300.0


class MinPQ:
    """Min priority queue implemented as an explicit binary heap.

    Items with equal keys are dequeued in insertion order.
    """

    def __init__(self):
        self._heap = []  # entries: (key, sequence, value)
        self._counter = 0

    @staticmethod
    def _less(a, b):
        return (a[0], a[1]) < (b[0], b[1])

    def insert(self, key, value):
        """Insert ``value`` with priority ``key``."""
        self._heap.append((key, self._counter, value))
        self._counter += 1
        self._sift_up(len(self._heap) - 1)

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def del_min(self):
        """Remove and return ``(key, value)`` with the smallest key."""
        if not self._heap:
            raise IndexError("priority queue underflow")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sift_down(0)
        return top[0], top[2]

    def is_empty(self):
        """Return True when the queue holds no items."""
        return not self._heap

    def size(self):
        """Return the number of items in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)

    def _sift_up(self, index):
        heap = self._heap
        while index > 0:
            parent = (index - 1) // 2
            if self._less(heap[index], heap[parent]):
                heap[index], heap[parent] = heap[parent], heap[index]
                index = parent
            else:
                break

    def _sift_down(self, index):
        heap = self._heap
        size = len(heap)
        while True:
            left = 2 * index + 1
            right = left + 1
            smallest = index
            if left < size and self._less(heap[left], heap[smallest]):
                smallest = left
            if right < size and self._less(heap[right], heap[smallest]):
                smallest = right
            if smallest == index:
                break
            heap[index], heap[smallest] = heap[smallest], heap[index]
            index = smallest


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``SUPPORTED_MODES``.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in SUPPORTED_MODES:
            raise ValueError(f"Unsupported mode '{mode}', expected one of {', '.join(SUPPORTED_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        if preferred_lines is None:
            preferred_lines = []
        elif isinstance(preferred_lines, str):
            preferred_lines = [preferred_lines]
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = [str(line) for line in preferred_lines]


class ShortestPath:
    """Dijkstra-based path search from one source station.

    Attributes:
        dist_to: dict mapping reachable station number -> travelled distance (meters)
            of the chosen path.
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._transfers_to = {}
        self._best_state = {}
        self._state_prev = {}
        self._preferred = {normalize_name(line) for line in self.config.preferred_lines}
        self._search()

    def _edge_cost(self, edge, is_transfer):
        """Compute the additive cost of traversing ``edge`` in the configured mode."""
        cost = float(edge.distance)
        mode = self.config.mode
        if is_transfer:
            if mode == MODE_LEAST_TRANSFER:
                cost += LEAST_TRANSFER_PENALTY_M
            elif mode == MODE_COMPREHENSIVE:
                cost += COMPREHENSIVE_TRANSFER_PENALTY_M
        if self._preferred and normalize_name(edge.line) not in self._preferred:
            cost += NON_PREFERRED_LINE_PENALTY_M
        return cost

    def _search(self):
        """Run Dijkstra over (station, last_line) states with lazy deletion."""
        if self.source not in self.graph.adj:
            return
        max_transfers = self.config.max_transfers
        start = (self.source, None)
        state_cost = {start: 0.0}
        state_info = {start: (0, 0.0)}  # state -> (transfers, distance)
        done = set()
        pq = MinPQ()
        pq.insert(0.0, start)

        while not pq.is_empty():
            cost, state = pq.del_min()
            if state in done:
                continue
            done.add(state)
            vertex, last_line = state
            transfers, distance = state_info[state]

            for edge in self.graph.neighbors(vertex):
                next_vertex = edge.other(vertex)
                is_transfer = last_line is not None and edge.line != last_line
                new_transfers = transfers + (1 if is_transfer else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                next_state = (next_vertex, edge.line)
                if next_state in done:
                    continue
                new_cost = cost + self._edge_cost(edge, is_transfer)
                if next_state not in state_cost or new_cost < state_cost[next_state]:
                    state_cost[next_state] = new_cost
                    state_info[next_state] = (new_transfers, distance + edge.distance)
                    self._state_prev[next_state] = (state, edge)
                    pq.insert(new_cost, next_state)

        # Pick the cheapest state for every station.
        best_cost = {}
        for state, cost in state_cost.items():
            station = state[0]
            if station not in best_cost or cost < best_cost[station]:
                best_cost[station] = cost
                self._best_state[station] = state
        for station, state in self._best_state.items():
            transfers, distance = state_info[state]
            self.dist_to[station] = distance
            self._transfers_to[station] = transfers

    def has_path_to(self, target):
        """Return True if ``target`` is reachable from the source."""
        return target in self._best_state

    def distance_to(self, target):
        """Return the travelled distance in meters to ``target``.

        Raises:
            PathNotFoundError: If ``target`` is unreachable.
        """
        if not self.has_path_to(target):
            raise PathNotFoundError(f"No path to station {target}")
        return self.dist_to[target]

    def path_with_edges(self, target):
        """Reconstruct the path to ``target``.

        Returns:
            tuple: (list of station numbers from source to target,
            list of Edge objects traversed between consecutive stations).

        Raises:
            PathNotFoundError: If ``target`` is unreachable.
        """
        if not self.has_path_to(target):
            raise PathNotFoundError(f"No path to station {target}")
        state = self._best_state[target]
        stations = [state[0]]
        edges = []
        while True:
            previous = self._state_prev.get(state)
            if previous is None:
                break
            prev_state, edge = previous
            edges.append(edge)
            stations.append(prev_state[0])
            state = prev_state
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to ``target``.

        Raises:
            PathNotFoundError: If ``target`` is unreachable.
        """
        if not self.has_path_to(target):
            raise PathNotFoundError(f"No path to station {target}")
        return self._transfers_to[target]
