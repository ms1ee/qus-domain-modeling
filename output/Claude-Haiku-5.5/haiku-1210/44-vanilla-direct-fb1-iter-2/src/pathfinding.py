"""Path calculation: priority queue, path configuration and Dijkstra-based shortest path.

The search runs over states (station, current line, transfers-used). Changing
lines at a station is a transfer; this is how multi-line interchange stations are
handled. Three query modes are supported:

- shortest_distance: minimize total distance (meters)
- least_transfer:    minimize transfers, then distance
- comprehensive:     minimize distance + transfer_penalty * transfers
"""
import heapq
import itertools

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Roughly 5 minutes expressed in meters at 1.5 minutes per kilometer.
DEFAULT_TRANSFER_PENALTY_M = 3333.0
# Extra cost added for riding a non-preferred line when a line preference is set.
DEFAULT_NON_PREFERRED_PENALTY_M = 500.0


class MinPQ:
    """Min priority queue implemented on top of a binary heap (heapq).

    Items with equal priority are dequeued in insertion order.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, item, priority):
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self):
        if not self._heap:
            raise IndexError("priority queue is empty")
        return heapq.heappop(self._heap)[2]

    def min(self):
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][2]

    def is_empty(self):
        return not self._heap

    def size(self):
        return len(self._heap)

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of MODES.
        max_transfers: maximum allowed transfers, or None for no limit.
        preferred_lines: list of line names; riding other lines is penalized when set.
        transfer_penalty: composite-mode cost of one transfer (meters equivalent).
        non_preferred_penalty: cost added per edge on non-preferred lines.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None,
                 transfer_penalty=DEFAULT_TRANSFER_PENALTY_M,
                 non_preferred_penalty=DEFAULT_NON_PREFERRED_PENALTY_M):
        if mode not in MODES:
            raise ValueError(f"unsupported mode {mode!r}; choose from {', '.join(MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) \
                    or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])
        self.transfer_penalty = float(transfer_penalty)
        self.non_preferred_penalty = float(non_preferred_penalty)


class _Label:
    """Best known information for a search state."""

    __slots__ = ("cost", "adjusted", "distance", "transfers", "prev_state", "edge")

    def __init__(self, cost, adjusted, distance, transfers, prev_state, edge):
        self.cost = cost            # comparable tuple used by the priority queue
        self.adjusted = adjusted    # distance plus line-preference penalties
        self.distance = distance    # true travel distance (meters)
        self.transfers = transfers  # transfers used so far
        self.prev_state = prev_state
        self.edge = edge            # edge used to reach this state


class ShortestPath:
    """Dijkstra's algorithm with a priority queue (O((V+E) log V) per state space).

    Attributes:
        dist_to: dict station number -> true distance (meters) of the chosen path.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"unknown source station number: {source!r}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._labels = {}       # state -> _Label
        self._node_best = {}    # station number -> best settled state
        self._preferred = {p.casefold() for p in self.config.preferred_lines}
        self._run()

    # ----- cost model -------------------------------------------------------
    def _line_penalty(self, line):
        if not self._preferred or line.casefold() in self._preferred:
            return 0.0
        return self.config.non_preferred_penalty

    def _cost(self, adjusted, transfers):
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, adjusted)
        if mode == MODE_COMPREHENSIVE:
            return (adjusted + self.config.transfer_penalty * transfers, adjusted)
        return (adjusted, transfers)

    # ----- search -----------------------------------------------------------
    def _run(self):
        max_transfers = self.config.max_transfers
        start = (self.source, None, 0)
        start_cost = self._cost(0.0, 0)
        self._labels[start] = _Label(start_cost, 0.0, 0.0, 0, None, None)

        pq = MinPQ()
        pq.insert(start, start_cost)
        settled = set()

        while not pq.is_empty():
            state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            label = self._labels[state]
            node, line, _ = state
            if node not in self._node_best:
                # First settled state of a station is its globally cheapest state.
                self._node_best[node] = state

            for edge in self.graph.adj(node):
                transfers = label.transfers
                if line is not None and edge.line != line:
                    transfers += 1
                    if max_transfers is not None and transfers > max_transfers:
                        continue
                key_transfers = transfers if max_transfers is not None else 0
                nxt = edge.other(node)
                new_state = (nxt, edge.line, key_transfers)
                if new_state in settled:
                    continue
                adjusted = label.adjusted + edge.weight + self._line_penalty(edge.line)
                cost = self._cost(adjusted, transfers)
                existing = self._labels.get(new_state)
                if existing is not None and existing.cost <= cost:
                    continue
                self._labels[new_state] = _Label(
                    cost, adjusted, label.distance + edge.weight, transfers, state, edge)
                pq.insert(new_state, cost)

        for node, state in self._node_best.items():
            self.dist_to[node] = self._labels[state].distance

    # ----- queries ----------------------------------------------------------
    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the current configuration."""
        return target in self._node_best

    def distance_to(self, target):
        """Return the distance (meters) of the path to ``target``."""
        if target not in self._node_best:
            raise ValueError(f"no path to station number {target!r}")
        return self.dist_to[target]

    def path_with_edges(self, target):
        """Return (station numbers, edges) of the path from source to target.

        Returns ([], []) if the target is unreachable.
        """
        if target not in self._node_best:
            return [], []
        state = self._node_best[target]
        nodes = []
        edges = []
        while state is not None:
            label = self._labels[state]
            nodes.append(state[0])
            if label.edge is not None:
                edges.append(label.edge)
            state = label.prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line transfers on the path to ``target``."""
        if target not in self._node_best:
            raise ValueError(f"no path to station number {target!r}")
        return self._labels[self._node_best[target]].transfers
