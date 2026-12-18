"""Path calculation: Dijkstra's shortest path with a heap-based priority queue.

The search runs over states (station, arrival line, transfer count) so that
transfers at multi-line interchange stations are modelled correctly. Three
query modes are supported:

    shortest_distance : minimise physical distance (meters),
    least_transfer    : minimise number of transfers, then distance,
    comprehensive     : composite score = distance + transfer penalty.

A soft penalty is applied to edges that are not on the preferred lines.
"""

import heapq
import itertools

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")

# Composite scoring: one transfer is worth about 5 minutes; at 1.5 min/km that is ~3333 m.
TRANSFER_PENALTY_M = 3333
# Lexicographic weight so that one extra transfer outweighs any realistic distance.
LEAST_TRANSFER_BASE = 10 ** 9
# Soft penalty added for each edge that is not on a preferred line.
PREFERENCE_PENALTY_M = 500


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed transfers, or None for no explicit limit.
        preferred_lines: List of preferred line names (empty means no preference).
    """

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode '{mode}'. Choose from {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []

    def is_preferred(self, line):
        """Return True if the line is preferred (or no preference is configured)."""
        if not self.preferred_lines:
            return True
        target = str(line).strip().lower()
        return any(target == str(p).strip().lower() for p in self.preferred_lines)


class MinPQ:
    """Min priority queue implemented on top of the binary heap in heapq."""

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert an item with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return (key, item) with the smallest key."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue has no items."""
        return not self._heap

    def __len__(self):
        return len(self._heap)


class _Label:
    """A search state reached during Dijkstra's algorithm."""

    __slots__ = ("node", "line", "distance", "transfers", "penalty", "cost", "prev", "edge")

    def __init__(self, node, line, distance, transfers, penalty, cost, prev, edge):
        self.node = node
        self.line = line
        self.distance = distance
        self.transfers = transfers
        self.penalty = penalty
        self.cost = cost
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Single-source optimal path computation using Dijkstra's algorithm.

    Attributes:
        dist_to: dict station number -> physical distance (meters) of the best route.
    """

    def __init__(self, graph, source, config=None):
        """Run the search from the source station.

        Args:
            graph: models.Graph instance.
            source: Station number of the origin.
            config: PathfindingConfig (defaults to shortest_distance without limits).

        Raises:
            ValueError: If the source is not part of the graph.
        """
        if not graph.has_node(source):
            raise ValueError(f"Source node {source!r} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._best = {}
        self._run()

    def _cost(self, distance, transfers, penalty):
        """Compute the scalar search cost of a state according to the mode."""
        mode = self.config.mode
        if mode == "least_transfer":
            return transfers * LEAST_TRANSFER_BASE + distance + penalty
        if mode == "comprehensive":
            return distance + transfers * TRANSFER_PENALTY_M + penalty
        return distance + penalty

    def _run(self):
        """Execute Dijkstra's algorithm over (node, line, transfers) states."""
        graph = self.graph
        config = self.config
        if config.max_transfers is not None:
            transfer_cap = config.max_transfers
        else:
            # Safety cap: no optimal route needs more transfers than lines + 1.
            transfer_cap = len({e.line for e in graph.edges()}) + 1

        pq = MinPQ()
        start = _Label(self.source, None, 0, 0, 0, 0.0, None, None)
        self._best = {self.source: start}
        pq.insert(0.0, start)
        settled = set()

        while not pq.is_empty():
            _, label = pq.del_min()
            state_key = (label.node, label.line, label.transfers)
            if state_key in settled:
                continue
            settled.add(state_key)

            for edge in graph.adjacent(label.node):
                transfers = label.transfers
                if label.line is not None and edge.line != label.line:
                    transfers += 1
                if transfers > transfer_cap:
                    continue
                if (edge.dest, edge.line, transfers) in settled:
                    continue

                distance = label.distance + edge.weight
                penalty = label.penalty
                if not config.is_preferred(edge.line):
                    penalty += PREFERENCE_PENALTY_M
                cost = self._cost(distance, transfers, penalty)
                child = _Label(edge.dest, edge.line, distance, transfers, penalty, cost, label, edge)

                best = self._best.get(edge.dest)
                if best is None or cost < best.cost:
                    self._best[edge.dest] = child
                pq.insert(cost, child)

        self.dist_to = {node: label.distance for node, label in self._best.items()}

    def has_path_to(self, target):
        """Return True if the target station is reachable under the configuration."""
        return target in self._best

    def path_with_edges(self, target):
        """Reconstruct the optimal path to the target by backtracking.

        Returns:
            tuple[list[int], list[Edge]]: Station numbers from source to target and the
            edges traversed. Both lists are empty if the target is unreachable.
        """
        label = self._best.get(target)
        if label is None:
            return [], []
        nodes = []
        edges = []
        current = label
        while current.prev is not None:
            nodes.append(current.node)
            edges.append(current.edge)
            current = current.prev
        nodes.append(current.node)
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the optimal path to target (0 if unreachable)."""
        label = self._best.get(target)
        return label.transfers if label is not None else 0
