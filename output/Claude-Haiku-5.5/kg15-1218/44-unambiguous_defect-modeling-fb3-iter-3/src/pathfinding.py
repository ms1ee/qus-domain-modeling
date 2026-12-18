"""Path computation: a binary-heap priority queue and Dijkstra's shortest-path search.

The search runs over states ``(station, line)`` so that transfers (line changes) can be
counted, limited and optimised. Three modes are supported:

* ``shortest_distance``  - minimise the total distance in meters.
* ``least_transfer``     - minimise the number of transfers first, distance second.
* ``comprehensive``      - distance plus a penalty for every transfer.

Optional line preference adds a penalty for riding lines that are not preferred.
"""

import heapq

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")
DEFAULT_MODE = "comprehensive"
DEFAULT_MAX_TRANSFERS = 10
TRANSFER_PENALTY_METERS = 500.0          # equivalent distance of one transfer (comprehensive mode)
LEAST_TRANSFER_WEIGHT = 1e9              # dominates distance so transfers are minimised first
PREFERRED_LINE_PENALTY_METERS = 300.0    # penalty per edge ridden on a non-preferred line


class MinPQ:
    """Min priority queue implemented on a binary heap (``heapq``).

    Items are stored as ``(priority, item)`` tuples in ``heap``. Insertion and removal
    of the minimum both cost O(log n).
    """

    def __init__(self):
        self.heap = []

    @property
    def size(self):
        """Number of entries currently in the queue."""
        return len(self.heap)

    def is_empty(self):
        """Return True if the queue has no entries."""
        return not self.heap

    def insert(self, item, priority):
        """Insert an item with the given priority."""
        heapq.heappush(self.heap, (float(priority), item))

    def del_min(self):
        """Remove and return ``(priority, item)`` with the smallest priority."""
        if not self.heap:
            raise IndexError("priority queue is empty")
        priority, item = heapq.heappop(self.heap)
        return priority, item


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum number of allowed transfers.
        preferred_lines: List of preferred line names (empty means no preference).
    """

    def __init__(self, mode=DEFAULT_MODE, max_transfers=DEFAULT_MAX_TRANSFERS, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unsupported mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
            raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class _SearchState:
    """A label of the search: arrival at ``node`` by riding ``line``."""

    __slots__ = ("node", "line", "distance", "transfers", "penalty", "prev", "edge")

    def __init__(self, node, line, distance, transfers, penalty, prev, edge):
        self.node = node
        self.line = line
        self.distance = distance      # accumulated real distance in meters
        self.transfers = transfers    # accumulated number of line changes
        self.penalty = penalty        # accumulated preference penalties
        self.prev = prev              # index of the previous state in the state list (-1 for start)
        self.edge = edge              # edge used to arrive (None for the start state)


class ShortestPath:
    """Dijkstra-based path search from a source station.

    Args:
        graph: The ``Graph`` to search.
        source: Station number of the origin.
        config: ``PathfindingConfig``; defaults to comprehensive mode without limits changes.

    Attributes:
        dist_to: dict station number -> real distance in meters of the best path found.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_node(source):
            raise KeyError(f"station number {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._states = []
        self._node_state = {}
        self._search()

    def _priority(self, state):
        """Return the queue priority of a state according to the configured mode."""
        mode = self.config.mode
        if mode == "shortest_distance":
            return state.distance + state.penalty
        if mode == "least_transfer":
            return state.transfers * LEAST_TRANSFER_WEIGHT + state.distance + state.penalty
        # comprehensive
        return state.distance + state.transfers * TRANSFER_PENALTY_METERS + state.penalty

    def _search(self):
        """Run Dijkstra's algorithm over (station, line) states."""
        cfg = self.config
        preferred = set(cfg.preferred_lines)
        states = self._states

        start = _SearchState(self.source, None, 0.0, 0, 0.0, -1, None)
        states.append(start)
        best = {(self.source, None): self._priority(start)}

        pq = MinPQ()
        pq.insert(0, best[(self.source, None)])

        while not pq.is_empty():
            priority, idx = pq.del_min()
            state = states[idx]
            key = (state.node, state.line)
            if priority > best.get(key, priority):
                continue  # stale queue entry, a better label was pushed later

            if state.node not in self._node_state:
                # the first finalised state of a station is its best label
                self._node_state[state.node] = idx
                self.dist_to[state.node] = state.distance

            for edge in self.graph.neighbors(state.node):
                transfers = state.transfers
                if state.line is not None and edge.line != state.line:
                    transfers += 1
                if transfers > cfg.max_transfers:
                    continue
                penalty = state.penalty
                if preferred and edge.line not in preferred:
                    penalty += PREFERRED_LINE_PENALTY_METERS
                nxt = _SearchState(
                    edge.dest, edge.line, state.distance + edge.weight,
                    transfers, penalty, idx, edge,
                )
                nxt_priority = self._priority(nxt)
                nxt_key = (edge.dest, edge.line)
                old = best.get(nxt_key)
                if old is not None and old <= nxt_priority:
                    continue
                best[nxt_key] = nxt_priority
                states.append(nxt)
                pq.insert(len(states) - 1, nxt_priority)

    def is_reachable(self, target):
        """Return True if a path from the source to ``target`` was found."""
        return target in self._node_state

    def path_with_edges(self, target):
        """Return the complete path to ``target``.

        Returns:
            tuple: (list of station numbers from source to target, list of Edge objects
            between consecutive stations). Both lists are empty if target is unreachable.
        """
        idx = self._node_state.get(target)
        if idx is None:
            return [], []
        nodes = []
        edges = []
        current = idx
        while current != -1:
            state = self._states[current]
            nodes.append(state.node)
            if state.edge is not None:
                edges.append(state.edge)
            current = state.prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of transfers on the path to ``target`` (0 if unreachable)."""
        idx = self._node_state.get(target)
        if idx is None:
            return 0
        return self._states[idx].transfers
