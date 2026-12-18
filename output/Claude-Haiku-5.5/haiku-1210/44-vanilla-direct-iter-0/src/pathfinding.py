"""Path calculation: priority queue and Dijkstra-based shortest path search.

The search runs over states (station number, line of the last edge) so that
line changes (transfers) can be counted exactly, which allows the
minimum-transfer, comprehensive and transfer-limited queries.
"""

import heapq
import itertools

from models import Edge  # noqa: F401  (re-exported type for readers)

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Composite scoring: one transfer is treated as this many meters of travel.
TRANSFER_PENALTY_M = 1500
# Extra cost (meters) added for each edge that is not on a preferred line.
PREFERENCE_PENALTY_M = 1000


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed number of transfers, or None (no limit).
        preferred_lines: List of preferred line names (empty means no preference).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []


class MinPQ:
    """Min priority queue backed by a binary heap (heapq).

    Items are stored with a monotonically increasing counter so that items
    with equal keys are never compared with each other.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert an item with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return the (key, item) pair with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self) -> bool:
        return not self._heap

    def __len__(self) -> int:
        return len(self._heap)


class ShortestPath:
    """Dijkstra-based single-source path search over a subway graph.

    Attributes:
        source: Source station number.
        config: The PathfindingConfig used for the search.
        dist_to: Mapping station number -> actual travelled distance (meters)
            of the best path found to that station.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"unknown source station number: {source!r}")
        self._graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._transfers = {}      # station number -> transfer count of best path
        self._labels = {}         # state -> (key, distance, transfers, prev_state, edge)
        self._best_state = {}     # station number -> best finalized state
        self._search()

    # ----- cost model --------------------------------------------------------
    def _key(self, distance, transfers, penalty):
        """Priority key of a label according to the configured mode."""
        cost = distance + penalty
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, cost)
        if mode == MODE_COMPREHENSIVE:
            return (cost + TRANSFER_PENALTY_M * transfers,)
        return (cost,)

    # ----- Dijkstra search ---------------------------------------------------
    def _search(self):
        cfg = self.config
        preferred = set(cfg.preferred_lines)
        max_transfers = cfg.max_transfers

        start = (self.source, None)
        start_label = (self._key(0, 0, 0), 0, 0, None, None)
        self._labels[start] = start_label

        pq = MinPQ()
        pq.insert(start_label[0], start)
        done = set()

        while not pq.is_empty():
            key, state = pq.del_min()
            label = self._labels[state]
            # Skip stale queue entries (a better label was found later).
            if key != label[0] or state in done:
                continue
            done.add(state)

            node, line = state
            dist, transfers = label[1], label[2]
            if node not in self._best_state:
                self._best_state[node] = state
                self.dist_to[node] = dist
                self._transfers[node] = transfers

            for edge in self._graph.adj(node):
                nxt = edge.other(node)
                new_transfers = transfers
                if line is not None and edge.line != line:
                    new_transfers += 1  # line change at `node` = transfer
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                new_dist = dist + edge.weight
                penalty = PREFERENCE_PENALTY_M if (preferred and edge.line not in preferred) else 0
                new_key = self._key(new_dist, new_transfers, penalty)
                next_state = (nxt, edge.line)
                existing = self._labels.get(next_state)
                if existing is not None and existing[0] <= new_key:
                    continue
                self._labels[next_state] = (new_key, new_dist, new_transfers, state, edge)
                pq.insert(new_key, next_state)

    # ----- queries -----------------------------------------------------------
    def has_path(self, target) -> bool:
        """Return True if ``target`` is reachable from the source under the constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the station numbers and edges of the best path to ``target``.

        Returns:
            (nodes, edges): nodes is ordered from source to target (inclusive);
            edges has len(nodes) - 1 items. ([], []) if unreachable.
        """
        if not self.has_path(target):
            return [], []
        state = self._best_state[target]
        nodes = []
        edges = []
        while True:
            label = self._labels[state]
            nodes.append(state[0])
            if label[3] is None:
                break
            edges.append(label[4])
            state = label[3]
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target) -> int:
        """Return the number of transfers on the best path to ``target`` (0 if unreachable)."""
        return self._transfers.get(target, 0)
