"""Shortest path computation on the subway graph.

The search is Dijkstra's algorithm driven by a binary-heap priority queue
(O((V+E) log V)). Because transfers and line preferences depend on the line
of the previous edge, the search runs over labelled states
``(station, line, transfer_count)``. The public results are still reported
per station.

Path modes:
    shortest_distance : minimise total distance.
    least_transfer    : minimise transfers first, then distance.
    comprehensive     : minimise distance plus a penalty per transfer.
"""

import heapq
import itertools

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent extra distance (meters) charged for each transfer in comprehensive mode.
TRANSFER_PENALTY_METERS = 800.0
# Extra cost (meters) for riding a line outside the passenger's preference.
LINE_PREFERENCE_PENALTY_METERS = 500.0


class MinPQ:
    """Min priority queue implemented on top of ``heapq`` (a binary heap)."""

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, value):
        """Insert ``value`` with priority ``key``."""
        heapq.heappush(self._heap, (key, next(self._counter), value))

    def del_min(self):
        """Remove and return ``(key, value)`` with the smallest key."""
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
        """Return True if the queue has no elements."""
        return not self._heap

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """Options controlling path search.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: Lines the passenger prefers; riding other lines is
            penalised in the search cost (not in the reported distance).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unknown path mode {mode!r}, expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers cannot be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []


class _Label:
    """Best known way of reaching a search state."""

    __slots__ = ("state", "meters", "transfers", "penalty", "cost", "prev", "edge")

    def __init__(self, state, meters, transfers, penalty, cost, prev, edge):
        self.state = state
        self.meters = meters
        self.transfers = transfers
        self.penalty = penalty
        self.cost = cost
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Dijkstra-based path search from a single source station.

    Attributes:
        source: Station number of the start.
        config: The ``PathfindingConfig`` used.
        dist_to: dict mapping reachable station numbers to the travelled
            distance (meters) of the chosen path.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_node(source):
            raise ValueError(f"source station {source!r} is not in the graph")
        self._graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._final_labels = {}
        self._compute()

    def _line_penalty(self, edge):
        """Extra search cost for riding a line the passenger does not prefer."""
        preferred = self.config.preferred_lines
        if preferred and edge.line not in preferred:
            return LINE_PREFERENCE_PENALTY_METERS
        return 0.0

    def _cost(self, meters, transfers, penalty):
        """Build the comparable search cost for the configured mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, meters + penalty)
        if mode == MODE_COMPREHENSIVE:
            return (meters + penalty + TRANSFER_PENALTY_METERS * transfers,)
        return (meters + penalty,)

    def _compute(self):
        """Run Dijkstra's algorithm over the labelled state space."""
        graph = self._graph
        config = self.config
        root_state = (self.source, None, 0)
        root = _Label(root_state, 0, 0, 0.0, self._cost(0, 0, 0.0), None, None)
        labels = {root_state: root}
        settled = set()
        pq = MinPQ()
        pq.insert(root.cost, root_state)

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            label = labels[state]
            node, prev_line, _ = state

            if node not in self._final_labels:
                self._final_labels[node] = label
                self.dist_to[node] = label.meters

            for edge in graph.adj(node):
                nxt = edge.other_end(node)
                transfers = label.transfers
                if prev_line is not None and edge.line != prev_line:
                    transfers += 1
                if config.max_transfers is not None and transfers > config.max_transfers:
                    continue
                nstate = (nxt, edge.line, transfers)
                if nstate in settled:
                    continue
                meters = label.meters + edge.distance
                penalty = label.penalty + self._line_penalty(edge)
                cost = self._cost(meters, transfers, penalty)
                old = labels.get(nstate)
                if old is not None and not cost < old.cost:
                    continue
                labels[nstate] = _Label(nstate, meters, transfers, penalty, cost, label, edge)
                pq.insert(cost, nstate)

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the current constraints."""
        return target in self._final_labels

    def distance_to(self, target):
        """Return the distance (meters) of the path to ``target``, or None."""
        label = self._final_labels.get(target)
        return None if label is None else label.meters

    def path_with_edges(self, target):
        """Return the station sequence and the edges of the path to ``target``.

        Returns:
            ``(stations, edges)`` where ``stations`` is a list of station numbers
            from source to target and ``edges`` the traversed edges. Both are
            empty lists if the target is unreachable.
        """
        label = self._final_labels.get(target)
        if label is None:
            return [], []
        nodes = []
        edges = []
        current = label
        while current is not None:
            nodes.append(current.state[0])
            if current.edge is not None:
                edges.append(current.edge)
            current = current.prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to ``target``.

        Returns 0 if the target is unreachable; check ``has_path_to`` first.
        """
        label = self._final_labels.get(target)
        return 0 if label is None else label.transfers
