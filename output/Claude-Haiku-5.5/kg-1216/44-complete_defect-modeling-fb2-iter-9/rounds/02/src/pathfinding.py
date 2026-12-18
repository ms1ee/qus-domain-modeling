"""Shortest-path computation for the subway network.

Implements Dijkstra's algorithm with a binary-heap priority queue (MinPQ).
The search runs over states (station, line used to arrive), which allows
exact transfer counting, maximum-transfer limits and line preferences.
"""

import heapq
import itertools

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance penalty (meters) added per transfer in comprehensive mode.
TRANSFER_PENALTY_METERS = 1000.0
# Equivalent distance penalty (meters) added per edge not on a preferred line.
PREFERENCE_PENALTY_METERS = 500.0


class PathNotFoundError(Exception):
    """Raised when no route satisfies the query constraints."""


class MinPQ:
    """Min priority queue backed by a binary heap (O(log n) insert and delete-min)."""

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, value):
        """Insert ``value`` with priority ``key``. Ties are broken by insertion order."""
        heapq.heappush(self._heap, (key, next(self._counter), value))

    def del_min(self):
        """Remove and return ``(key, value)`` with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, value = heapq.heappop(self._heap)
        return key, value

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    @property
    def size(self):
        """Number of items in the queue."""
        return len(self._heap)


class PathfindingConfig:
    """Query configuration for path computation.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum number of line changes allowed, or None for no limit.
        preferred_lines: Lines that are preferred; other lines incur a penalty.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        """Create a configuration.

        Raises:
            ValueError: If the mode is unknown or max_transfers is negative/invalid.
        """
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode {mode!r}; expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class ShortestPath:
    """Dijkstra-based optimal path computation from one source station.

    After construction the search is complete; the results can be queried for
    any target station.

    Attributes:
        source: Source station number.
        config: The PathfindingConfig in use.
        dist_to: Mapping station number -> real travelled distance in meters.
    """

    def __init__(self, graph, source, config=None):
        """Run the search.

        Args:
            graph: A models.Graph.
            source: Station number of the starting station.
            config: Optional PathfindingConfig (defaults to shortest-distance mode).

        Raises:
            ValueError: If the source is not a vertex of the graph.
        """
        if not graph.has_vertex(source):
            raise ValueError(f"source station {source!r} is not in the graph")
        self._graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self._preferred = set(self.config.preferred_lines)
        self.dist_to = {}
        self._transfers = {}
        self._best_state = {}
        self._pred = {}
        self._info = {}
        self._run()

    def _key(self, cost, transfers):
        """Compute the priority key of a state according to the query mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, cost)
        if mode == MODE_COMPREHENSIVE:
            return (cost + TRANSFER_PENALTY_METERS * transfers, transfers)
        return (cost, transfers)

    def _preference_penalty(self, line):
        """Return the extra cost of traversing an edge on ``line``."""
        if self._preferred and line not in self._preferred:
            return PREFERENCE_PENALTY_METERS
        return 0.0

    def _run(self):
        """Execute Dijkstra's algorithm over (station, arrival line) states."""
        start = (self.source, None)
        self._info[start] = (0.0, 0.0, 0)  # (real distance, cost, transfers)
        best = {start: self._key(0.0, 0)}
        queue = MinPQ()
        queue.insert(best[start], start)
        settled = set()
        max_transfers = self.config.max_transfers

        while not queue.is_empty():
            key, state = queue.del_min()
            if state in settled or key > best[state]:
                continue  # stale queue entry
            settled.add(state)
            node, line = state
            real, cost, transfers = self._info[state]

            if node not in self._best_state:
                # First settled state of a node has the minimal key for that node.
                self._best_state[node] = state
                self.dist_to[node] = real
                self._transfers[node] = transfers

            for edge in self._graph.adj(node):
                next_node = edge.other(node)
                new_transfers = transfers + (1 if line is not None and line != edge.line else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                new_state = (next_node, edge.line)
                new_cost = cost + edge.weight + self._preference_penalty(edge.line)
                new_key = self._key(new_cost, new_transfers)
                if new_state in best and new_key >= best[new_state]:
                    continue
                best[new_state] = new_key
                self._info[new_state] = (real + edge.weight, new_cost, new_transfers)
                self._pred[new_state] = (state, edge)
                queue.insert(new_key, new_state)

    def has_path(self, target):
        """Return True if ``target`` is reachable under the query constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the station sequence and edge sequence from source to target.

        Returns:
            tuple: (list of station numbers, list of Edge objects). The edge list
            has one element fewer than the station list.

        Raises:
            PathNotFoundError: If the target is unreachable.
        """
        if target not in self._best_state:
            raise PathNotFoundError(f"no path to station {target!r} under the current constraints")
        nodes = []
        edges = []
        state = self._best_state[target]
        while True:
            nodes.append(state[0])
            if state[1] is None:  # the source start state
                break
            previous, edge = self._pred[state]
            edges.append(edge)
            state = previous
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_distance(self, target):
        """Return the real travelled distance in meters to ``target``."""
        if target not in self.dist_to:
            raise PathNotFoundError(f"no path to station {target!r} under the current constraints")
        return self.dist_to[target]

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to ``target``.

        Raises:
            PathNotFoundError: If the target is unreachable.
        """
        if target not in self._transfers:
            raise PathNotFoundError(f"no path to station {target!r} under the current constraints")
        return self._transfers[target]
