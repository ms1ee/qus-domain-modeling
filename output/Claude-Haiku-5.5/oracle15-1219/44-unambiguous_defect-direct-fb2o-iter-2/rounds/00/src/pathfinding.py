"""Shortest-path computation for the subway network.

Dijkstra's algorithm is run over states ``(station, current_line, transfers)``
so that line changes (transfers) can be counted, limited and penalised.
A binary-heap priority queue (``MinPQ``) provides O((V+E) log V) behaviour.
"""

import math

from models import Graph  # noqa: F401  (used for type documentation)

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Weight (in metres-equivalent) added for every transfer, per mode.
# least_transfer uses a value far larger than any realistic distance so that
# the number of transfers dominates the choice of route.
LEAST_TRANSFER_WEIGHT = 1_000_000_000.0
COMPREHENSIVE_TRANSFER_PENALTY = 800.0
# Penalty (metres-equivalent) for each segment not on a preferred line.
LINE_PREFERENCE_PENALTY = 500.0


class MinPQ:
    """Min-priority queue implemented as a binary heap.

    Items are stored with a numeric key; the item with the smallest key is
    returned first. Duplicate keys are allowed.
    """

    def __init__(self):
        self._keys = []
        self._items = []

    def size(self):
        """Return the number of elements in the queue."""
        return len(self._keys)

    def is_empty(self):
        """Return True if the queue holds no elements."""
        return not self._keys

    def min_key(self):
        """Return the smallest key without removing it."""
        if self.is_empty():
            raise IndexError("min_key() called on an empty MinPQ")
        return self._keys[0]

    def insert(self, key, item):
        """Insert ``item`` with priority ``key``."""
        self._keys.append(key)
        self._items.append(item)
        self._swim(len(self._keys) - 1)

    def del_min(self):
        """Remove and return the ``(key, item)`` pair with the smallest key."""
        if self.is_empty():
            raise IndexError("del_min() called on an empty MinPQ")
        min_key, min_item = self._keys[0], self._items[0]
        last_key = self._keys.pop()
        last_item = self._items.pop()
        if self._keys:
            self._keys[0] = last_key
            self._items[0] = last_item
            self._sink(0)
        return min_key, min_item

    def _swim(self, k):
        """Move the element at index ``k`` up until heap order is restored."""
        keys, items = self._keys, self._items
        while k > 0:
            parent = (k - 1) // 2
            if keys[parent] <= keys[k]:
                break
            keys[parent], keys[k] = keys[k], keys[parent]
            items[parent], items[k] = items[k], items[parent]
            k = parent

    def _sink(self, k):
        """Move the element at index ``k`` down until heap order is restored."""
        keys, items = self._keys, self._items
        n = len(keys)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and keys[child + 1] < keys[child]:
                child += 1
            if keys[k] <= keys[child]:
                break
            keys[k], keys[child] = keys[child], keys[k]
            items[k], items[child] = items[child], items[k]
            k = child


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: maximum allowed number of transfers, or None for no limit.
        preferred_lines: list of line names that are preferred; segments on
            other lines receive a penalty. Empty list means no preference.
    """

    def __init__(self, mode=MODE_COMPREHENSIVE, max_transfers=None, preferred_lines=None):
        if mode not in MODES:
            raise ValueError(f"Unknown path mode '{mode}'; expected one of {MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])

    def transfer_weight(self):
        """Return the extra cost added to every transfer for the configured mode."""
        if self.mode == MODE_SHORTEST_DISTANCE:
            return 0.0
        if self.mode == MODE_LEAST_TRANSFER:
            return LEAST_TRANSFER_WEIGHT
        return COMPREHENSIVE_TRANSFER_PENALTY

    def __repr__(self):
        return (f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
                f"preferred_lines={self.preferred_lines!r})")


class ShortestPath:
    """Dijkstra-based shortest path from a source station.

    Attributes:
        dist_to: dict station number -> actual travelled distance in metres of
            the chosen path (only reachable stations are present).
        transfers_to: dict station number -> number of transfers on the chosen path.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Source vertex {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()

        self.dist_to = {}
        self.transfers_to = {}
        self._cost_to = {}        # station -> best weighted cost
        self._best_state = {}     # station -> best (station, line, transfers) state
        self._state_cost = {}     # state -> weighted cost
        self._state_meters = {}   # state -> travelled metres
        self._edge_to = {}        # state -> (previous state, Edge)

        self._run()

    # ------------------------------------------------------------------
    # Dijkstra
    # ------------------------------------------------------------------
    def _line_count(self):
        """Return the number of distinct lines present in the graph."""
        return len({edge.line for edge in self.graph.edges()})

    def _run(self):
        cfg = self.config
        transfer_weight = cfg.transfer_weight()
        max_transfers = cfg.max_transfers
        if max_transfers is None:
            # Finite bound so that the state space stays finite.
            max_transfers = self._line_count() + 1
        preferred = set(cfg.preferred_lines)

        start = (self.source, None, 0)
        self._state_cost[start] = 0.0
        self._state_meters[start] = 0.0

        pq = MinPQ()
        pq.insert(0.0, start)
        settled = set()

        while not pq.is_empty():
            cost, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)

            node, line, transfers = state
            base_meters = self._state_meters[state]

            for edge in self.graph.adjacent(node):
                transfer = line is not None and edge.line != line
                new_transfers = transfers + 1 if transfer else transfers
                if new_transfers > max_transfers:
                    continue

                nxt = edge.other(node)
                step = float(edge.distance)
                if transfer:
                    step += transfer_weight
                if preferred and edge.line not in preferred:
                    step += LINE_PREFERENCE_PENALTY

                new_state = (nxt, edge.line, new_transfers)
                if new_state in settled:
                    continue
                new_cost = cost + step
                if new_cost < self._state_cost.get(new_state, math.inf):
                    self._state_cost[new_state] = new_cost
                    self._state_meters[new_state] = base_meters + edge.distance
                    self._edge_to[new_state] = (state, edge)
                    pq.insert(new_cost, new_state)

        self._summarize()

    def _summarize(self):
        """Pick the best state for every station and fill the public dictionaries."""
        for state, cost in self._state_cost.items():
            node = state[0]
            if node not in self._cost_to or cost < self._cost_to[node]:
                self._cost_to[node] = cost
                self._best_state[node] = state
        for node, state in self._best_state.items():
            self.dist_to[node] = self._state_meters[state]
            self.transfers_to[node] = state[2]

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def has_path(self, target):
        """Return True if ``target`` is reachable from the source."""
        return target in self._best_state

    def distance_to(self, target):
        """Return the travelled distance (metres) to ``target``, or infinity."""
        return self.dist_to.get(target, math.inf)

    def get_transfer_count(self, target):
        """Return the number of transfers on the path to ``target`` (0 if unreachable)."""
        return self.transfers_to.get(target, 0)

    def path_with_edges(self, target):
        """Return ``(stations, edges)`` for the best path to ``target``.

        ``stations`` is the ordered list of station numbers from the source to
        the target; ``edges`` the ordered list of Edge objects between them.
        Both lists are empty if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        nodes = [state[0]]
        edges = []
        while state in self._edge_to:
            prev_state, edge = self._edge_to[state]
            edges.append(edge)
            nodes.append(prev_state[0])
            state = prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges
