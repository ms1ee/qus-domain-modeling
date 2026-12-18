"""Shortest path computation with Dijkstra's algorithm and a binary-heap priority queue.

The search runs over states ``(station, line, transfers)`` so that line changes
(transfers) can be counted and limited correctly at multi-line interchange
stations. Each transition has a nonnegative tuple cost, which keeps Dijkstra's
algorithm correct under lexicographic ordering.
"""

from models import Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Upper bound on transfers explored when no --max_transfers limit is given.
DEFAULT_TRANSFER_CAP = 10
# Penalty (in meters-equivalent) added for each transfer in comprehensive mode.
TRANSFER_PENALTY_M = 1000.0
# Penalty (in meters-equivalent) for riding a non-preferred line in comprehensive mode.
PREFERENCE_PENALTY_M = 500.0


class MinPQ:
    """Min priority queue implemented as a binary heap.

    Items are stored with comparable keys; ``del_min`` returns the item with
    the smallest key. Insert and delete-min are O(log n).
    """

    def __init__(self):
        self._heap = []

    def __len__(self):
        return len(self._heap)

    def is_empty(self):
        """Return True if the queue has no elements."""
        return not self._heap

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def insert(self, key, item):
        """Insert an item with the given priority key."""
        self._heap.append((key, item))
        self._swim(len(self._heap) - 1)

    def del_min(self):
        """Remove and return a ``(key, item)`` pair with the smallest key."""
        if not self._heap:
            raise IndexError("priority queue underflow")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sink(0)
        return top[0], top[1]

    def _swim(self, index):
        """Move the element at ``index`` up until the heap order holds."""
        heap = self._heap
        while index > 0:
            parent = (index - 1) // 2
            if heap[index][0] < heap[parent][0]:
                heap[index], heap[parent] = heap[parent], heap[index]
                index = parent
            else:
                break

    def _sink(self, index):
        """Move the element at ``index`` down until the heap order holds."""
        heap = self._heap
        size = len(heap)
        while True:
            child = 2 * index + 1
            if child >= size:
                break
            if child + 1 < size and heap[child + 1][0] < heap[child][0]:
                child += 1
            if heap[child][0] < heap[index][0]:
                heap[index], heap[child] = heap[child], heap[index]
                index = child
            else:
                break


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: List of line names the passenger prefers.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class ShortestPath:
    """Dijkstra-based shortest path computation from a single source station.

    Attributes:
        dist_to: Mapping of station number to the total travel distance in
            meters of the best route found to that station.
    """

    def __init__(self, graph, source, config=None):
        if not isinstance(graph, Graph):
            raise TypeError("graph must be a Graph instance")
        if not graph.has_vertex(source):
            raise ValueError(f"Unknown source station number: {source}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self._preferred = set(self.config.preferred_lines)
        self.dist_to = {}
        self._best_state = {}
        self._prev = {}
        self._run()

    # ---------------------------------------------------------------- costing
    def _step_cost(self, prev_line, edge):
        """Return the nonnegative cost tuple of traversing ``edge``.

        The tuple is compared lexicographically. Its meaning depends on the mode.
        """
        change = 1 if prev_line is not None and prev_line != edge.line else 0
        off_preference = 1 if self._preferred and edge.line not in self._preferred else 0
        distance = edge.distance
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (change, distance, off_preference)
        if mode == MODE_COMPREHENSIVE:
            primary = distance + TRANSFER_PENALTY_M * change + PREFERENCE_PENALTY_M * off_preference
            return (primary, off_preference, distance)
        return (distance, off_preference, change)

    # ------------------------------------------------------------------- run
    def _run(self):
        """Execute Dijkstra's algorithm over the (station, line, transfers) state space."""
        cap = self.config.max_transfers
        if cap is None:
            cap = DEFAULT_TRANSFER_CAP

        zero = (0, 0, 0)
        start = (self.source, None, 0)
        best_cost = {start: zero}
        meters = {start: 0}
        self._prev = {}
        done = set()

        pq = MinPQ()
        pq.insert(zero, start)
        while not pq.is_empty():
            _, state = pq.del_min()
            if state in done:
                continue
            done.add(state)
            cost = best_cost[state]
            node, line, transfers = state

            for edge in self.graph.edges_from(node):
                change = 1 if line is not None and line != edge.line else 0
                new_transfers = transfers + change
                if new_transfers > cap:
                    continue
                new_state = (edge.dest, edge.line, new_transfers)
                if new_state in done:
                    continue
                step = self._step_cost(line, edge)
                new_cost = (cost[0] + step[0], cost[1] + step[1], cost[2] + step[2])
                if new_state not in best_cost or new_cost < best_cost[new_state]:
                    best_cost[new_state] = new_cost
                    meters[new_state] = meters[state] + edge.distance
                    self._prev[new_state] = (state, edge)
                    pq.insert(new_cost, new_state)

        # Pick the best state for every station.
        self._best_state = {}
        for state, cost in best_cost.items():
            node = state[0]
            current = self._best_state.get(node)
            if current is None or cost < best_cost[current]:
                self._best_state[node] = state
        self.dist_to = {node: meters[state] for node, state in self._best_state.items()}

    # ---------------------------------------------------------------- queries
    def has_path(self, target):
        """Return True if ``target`` is reachable from the source under the constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the station sequence and edge sequence from source to target.

        Returns:
            A tuple ``(stations, edges)`` where ``stations`` is a list of station
            numbers beginning with the source and ending with the target, and
            ``edges`` is the list of traversed ``Edge`` objects oriented in travel
            direction. Returns ``([], [])`` if the target is unreachable.
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []
        edges = []
        current = state
        while current in self._prev:
            previous, edge = self._prev[current]
            edges.append(edge)
            current = previous
        edges.reverse()
        stations = [self.source] + [edge.dest for edge in edges]
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the best route to ``target``.

        Returns 0 if the target is unreachable.
        """
        state = self._best_state.get(target)
        if state is None:
            return 0
        return state[2]
