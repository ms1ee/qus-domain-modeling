"""Path finding for the subway network.

Implements a priority-queue based Dijkstra search (``MinPQ`` backed by the
``heapq`` binary heap) with support for three query modes, a maximum
transfer limit and a line preference. Transfers are modelled by searching
over states of the form ``(station number, line used to arrive)`` so that
line changes at interchange stations are handled explicitly.
"""

import heapq
import itertools

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")

# Penalty (in meters) added per transfer in comprehensive mode.
TRANSFER_PENALTY_M = 1500.0
# Penalty (in meters) added to each edge that is not on a preferred line.
PREFERENCE_PENALTY_M = 1000.0


class PathfindingConfig:
    """Configuration of a path search.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum number of allowed transfers, or None for no limit.
        preferred_lines: List of preferred line names; empty means no preference.
    """

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown path mode '{mode}'; expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []

    def is_preferred(self, line):
        """Return True if the line is acceptable without penalty."""
        if not self.preferred_lines:
            return True
        return line in self.preferred_lines

    def weight_of(self, edge):
        """Search weight of an edge: its distance plus a penalty if the line is not preferred."""
        penalty = 0.0 if self.is_preferred(edge.line) else PREFERENCE_PENALTY_M
        return edge.distance + penalty

    def priority(self, weighted_distance, transfers):
        """Priority key used by the search for the given accumulated values.

        Keys are tuples that grow monotonically along any path, which is required
        for Dijkstra's algorithm to be correct.
        """
        if self.mode == "shortest_distance":
            return (weighted_distance,)
        if self.mode == "least_transfer":
            return (transfers, weighted_distance)
        # comprehensive: balance distance and transfer inconvenience
        return (weighted_distance + TRANSFER_PENALTY_M * transfers,)


class MinPQ:
    """Minimum priority queue implemented on top of a binary heap.

    Items are stored as ``(priority, sequence, item)`` triples; the sequence
    number guarantees a stable ordering and avoids comparing items directly.
    """

    def __init__(self):
        self.heap = []
        self._counter = itertools.count()

    @property
    def size(self):
        """Number of elements in the queue."""
        return len(self.heap)

    def is_empty(self):
        """Return True if the queue has no elements."""
        return not self.heap

    def insert(self, priority, item):
        """Insert an item with the given priority in O(log n)."""
        heapq.heappush(self.heap, (priority, next(self._counter), item))

    def min_priority(self):
        """Return the smallest priority without removing it."""
        if not self.heap:
            raise IndexError("min_priority from an empty priority queue")
        return self.heap[0][0]

    def del_min(self):
        """Remove and return ``(priority, item)`` with the smallest priority in O(log n)."""
        if not self.heap:
            raise IndexError("del_min from an empty priority queue")
        priority, _, item = heapq.heappop(self.heap)
        return priority, item


class ShortestPath:
    """Single-source shortest path computation using Dijkstra's algorithm.

    Attributes:
        dist_to: Mapping of station number to the actual distance in meters of
            the chosen path from the source (only reachable stations).
        edge_to: Mapping of station number to the Edge used to reach it.
    """

    def __init__(self, graph, source, config=None):
        """Run the search immediately.

        Args:
            graph: The Graph to search.
            source: Station number of the origin.
            config: Optional PathfindingConfig; defaults to shortest-distance mode.

        Raises:
            ValueError: If the source station is not part of the graph.
        """
        if not graph.has_node(source):
            raise ValueError(f"Source station {source!r} is not part of the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self.edge_to = {}
        self._transfers = {}
        self._best_state = {}
        self._prev = {}
        self._search()

    def _search(self):
        """Dijkstra search over (station, arrival line) states."""
        cfg = self.config
        start = (self.source, None)
        info = {
            start: {
                "priority": cfg.priority(0.0, 0),
                "distance": 0.0,
                "weighted": 0.0,
                "transfers": 0,
            }
        }
        pq = MinPQ()
        pq.insert(info[start]["priority"], start)
        settled = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            node, line = state
            data = info[state]

            # The first settled state of a node has the minimum priority for that node.
            if node not in self._best_state:
                self._best_state[node] = state
                self.dist_to[node] = data["distance"]
                self._transfers[node] = data["transfers"]
                if state in self._prev:
                    self.edge_to[node] = self._prev[state][1]

            for edge in self.graph.neighbors(node):
                transfers = data["transfers"]
                if line is not None and line != edge.line:
                    transfers += 1
                if cfg.max_transfers is not None and transfers > cfg.max_transfers:
                    continue

                new_state = (edge.dest, edge.line)
                if new_state in settled:
                    continue
                weighted = data["weighted"] + cfg.weight_of(edge)
                priority = cfg.priority(weighted, transfers)
                existing = info.get(new_state)
                if existing is None or priority < existing["priority"]:
                    info[new_state] = {
                        "priority": priority,
                        "distance": data["distance"] + edge.distance,
                        "weighted": weighted,
                        "transfers": transfers,
                    }
                    self._prev[new_state] = (state, edge)
                    pq.insert(priority, new_state)

    def has_path(self, target):
        """Return True if the target station is reachable under the configuration."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Reconstruct the path from the source to the target.

        Returns:
            tuple: ``(stations, edges)`` where ``stations`` is the list of station
            numbers from source to target and ``edges`` the list of Edge objects
            between consecutive stations. Both are empty if the target is unreachable.
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []
        nodes = [target]
        edges = []
        while state in self._prev:
            prev_state, edge = self._prev[state]
            edges.append(edge)
            nodes.append(prev_state[0])
            state = prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Number of line changes on the chosen path to target, or -1 if unreachable."""
        return self._transfers.get(target, -1)
