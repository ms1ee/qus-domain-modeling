"""Path calculation: heap-based priority queue and Dijkstra shortest path search.

The search runs over states (station, line-of-last-edge). This allows exact
counting of line changes (transfers) at multi-line interchange stations.
"""

import heapq
import itertools

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance (meters) added per transfer in comprehensive mode.
TRANSFER_PENALTY_M = 800.0
# Equivalent distance (meters) added per edge on a non-preferred line.
LINE_PREFERENCE_PENALTY_M = 300.0


class MinPQ:
    """Binary-heap min priority queue (O(log n) insert and delete-min).

    Ties in priority are broken by insertion order.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, item, priority):
        """Insert ``item`` with the given priority."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self):
        """Remove and return the item with the smallest priority."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return heapq.heappop(self._heap)[2]

    def min_priority(self):
        """Return the smallest priority without removing the item."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self):
        return not self._heap

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE.
        max_transfers: maximum allowed transfers, or None for no limit.
        preferred_lines: list of line names preferred by the passenger.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class _Label:
    """Best known label for a search state."""

    __slots__ = ("cost", "dist", "transfers", "penalty", "prev", "edge")

    def __init__(self, cost, dist, transfers, penalty, prev, edge):
        self.cost = cost
        self.dist = dist
        self.transfers = transfers
        self.penalty = penalty
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Single-source optimal path search using Dijkstra's algorithm.

    The search is executed eagerly on construction.

    Attributes:
        source: source station number.
        dist_to: dict mapping reachable station numbers to the physical distance
            (meters) of the chosen path from the source.
    """

    def __init__(self, graph, source, config=None):
        self._graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self._labels = {}   # state (node, line) -> _Label
        self._final = {}    # node -> best state reaching it
        self._compute()

    def _cost(self, dist, transfers, penalty):
        """Build the comparable cost tuple for the configured mode."""
        total = dist + penalty
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, total)
        if mode == MODE_COMPREHENSIVE:
            return (total + TRANSFER_PENALTY_M * transfers, transfers)
        return (total, transfers)

    def _compute(self):
        """Run Dijkstra's algorithm over (station, line) states."""
        max_t = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        start = (self.source, None)
        self._labels[start] = _Label(self._cost(0, 0, 0), 0, 0, 0, None, None)
        pq = MinPQ()
        pq.insert(start, self._labels[start].cost)
        settled = set()

        while not pq.is_empty():
            state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            node, line = state
            label = self._labels[state]

            for edge in self._graph.adj(node):
                nxt = edge.other(node)
                transfers = label.transfers
                if line is not None and edge.line != line:
                    transfers += 1
                if max_t is not None and transfers > max_t:
                    continue
                new_state = (nxt, edge.line)
                if new_state in settled:
                    continue
                dist = label.dist + edge.weight
                penalty = label.penalty
                if preferred and edge.line not in preferred:
                    penalty += LINE_PREFERENCE_PENALTY_M
                cost = self._cost(dist, transfers, penalty)
                old = self._labels.get(new_state)
                if old is None or cost < old.cost:
                    self._labels[new_state] = _Label(cost, dist, transfers, penalty, state, edge)
                    pq.insert(new_state, cost)

        # Choose the best final state for every reachable station.
        for state, label in self._labels.items():
            node = state[0]
            best = self._final.get(node)
            if best is None or label.cost < self._labels[best].cost:
                self._final[node] = state
        for node, state in self._final.items():
            self.dist_to[node] = self._labels[state].dist

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the configured constraints."""
        return target in self._final

    def path_with_edges(self, target):
        """Return the station sequence and edge sequence from source to target.

        Returns:
            tuple: (list of station numbers, list of Edge objects). Both lists are
            empty if the target is unreachable.
        """
        if target not in self._final:
            return [], []
        state = self._final[target]
        nodes = []
        edges = []
        while state is not None:
            label = self._labels[state]
            nodes.append(state[0])
            if label.edge is not None:
                edges.append(label.edge)
            state = label.prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to ``target``.

        Returns 0 if the target is unreachable.
        """
        if target not in self._final:
            return 0
        return self._labels[self._final[target]].transfers
