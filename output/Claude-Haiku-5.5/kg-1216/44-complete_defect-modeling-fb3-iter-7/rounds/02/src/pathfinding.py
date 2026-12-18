"""Shortest path computation using Dijkstra's algorithm with a binary-heap priority queue.

Search states are pairs (station number, line of the last edge taken). Keeping the
line in the state allows transfer counting, transfer limits and line preferences to
be handled exactly as part of the Dijkstra search. Complexity is O((V+E) log V)
in the number of states explored.
"""

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Extra cost (in meter-equivalents) added for every line change, per query mode.
TRANSFER_PENALTY_METERS = {
    MODE_SHORTEST_DISTANCE: 0.0,
    MODE_LEAST_TRANSFER: 1e9,      # transfers dominate the cost
    MODE_COMPREHENSIVE: 1500.0,    # balance between distance and transfers
}

# Extra cost added for riding a line that is not in the preferred line list.
PREFERENCE_PENALTY_METERS = 800.0


class PathNotFoundError(Exception):
    """Raised when no path exists between two stations under the given constraints."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum number of allowed transfers, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unsupported mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class MinPQ:
    """Min priority queue implemented as an explicit binary heap.

    Entries with equal priority are dequeued in insertion order.
    """

    def __init__(self):
        self._heap = []   # entries: (priority, sequence number, item)
        self._seq = 0

    def __len__(self):
        return len(self._heap)

    def size(self):
        """Return the number of queued items."""
        return len(self._heap)

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    def insert(self, item, priority):
        """Insert an item with the given priority."""
        self._heap.append((priority, self._seq, item))
        self._seq += 1
        self._sift_up(len(self._heap) - 1)

    def min_priority(self):
        """Return the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def del_min(self):
        """Remove and return the item with the smallest priority."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sift_down(0)
        return top[2]

    def _less(self, i, j):
        a = self._heap[i]
        b = self._heap[j]
        return (a[0], a[1]) < (b[0], b[1])

    def _swap(self, i, j):
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]

    def _sift_up(self, k):
        while k > 0:
            parent = (k - 1) // 2
            if self._less(k, parent):
                self._swap(k, parent)
                k = parent
            else:
                break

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


class ShortestPath:
    """Dijkstra-based optimal path computation from one source station.

    The search runs on construction. Afterwards:
        dist_to: dict station number -> best total cost found (meters plus penalties).
        path_with_edges(target) returns the station sequence and edges.
        get_transfer_count(target) returns the number of line changes on the path.
    """

    def __init__(self, graph, source, config=None):
        if config is None:
            config = PathfindingConfig()
        if not graph.has_node(source):
            raise ValueError(f"unknown source station number: {source}")

        self.graph = graph
        self.source = source
        self.config = config
        self.algorithm = "Dijkstra"
        self.mode = config.mode
        self.max_transfers = config.max_transfers
        self.line_preference = list(config.preferred_lines)

        self.dist_to = {}
        self._start_state = (source, None)
        self._best_state = {}   # station number -> best search state reaching it
        self._parent = {}       # state -> (previous state, edge used)
        self._run()

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line) states."""
        graph = self.graph
        preferred = set(self.line_preference)
        transfer_penalty = TRANSFER_PENALTY_METERS[self.mode]

        start = self._start_state
        cost = {start: 0.0}
        transfers = {start: 0}
        self._parent = {}
        self.dist_to = {self.source: 0.0}
        self._best_state = {self.source: start}

        pq = MinPQ()
        pq.insert(start, 0.0)
        settled = set()

        while not pq.is_empty():
            state = pq.del_min()
            if state in settled:
                continue  # stale queue entry
            settled.add(state)

            node, line = state
            base_cost = cost[state]
            base_transfers = transfers[state]

            for edge in graph.adj(node):
                # A transfer happens when the line changes between consecutive edges.
                is_transfer = line is not None and edge.line != line
                new_transfers = base_transfers + (1 if is_transfer else 0)
                if self.max_transfers is not None and new_transfers > self.max_transfers:
                    continue

                step = edge.weight
                if is_transfer:
                    step += transfer_penalty
                if preferred and edge.line not in preferred:
                    step += PREFERENCE_PENALTY_METERS

                new_cost = base_cost + step
                next_state = (edge.dest, edge.line)
                if next_state in settled:
                    continue
                if next_state in cost and new_cost >= cost[next_state]:
                    continue

                cost[next_state] = new_cost
                transfers[next_state] = new_transfers
                self._parent[next_state] = (state, edge)
                pq.insert(next_state, new_cost)

                if new_cost < self.dist_to.get(edge.dest, float("inf")):
                    self.dist_to[edge.dest] = new_cost
                    self._best_state[edge.dest] = next_state

    def is_reachable(self, target):
        """Return True if the target station can be reached under the constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Reconstruct the path from the source to the target.

        Returns:
            (list[int], list[Edge]): Station numbers from source to target, and the
            edges traversed between consecutive stations.

        Raises:
            PathNotFoundError: If the target is unreachable.
        """
        state = self._best_state.get(target)
        if state is None:
            raise PathNotFoundError(f"no path to station number {target}")

        edges = []
        while state != self._start_state:
            previous, edge = self._parent[state]
            edges.append(edge)
            state = previous
        edges.reverse()

        nodes = [self.source] + [edge.dest for edge in edges]
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to the target."""
        _, edges = self.path_with_edges(target)
        return sum(1 for i in range(1, len(edges)) if edges[i].line != edges[i - 1].line)
