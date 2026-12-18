"""Shortest path search on the subway graph.

Dijkstra's algorithm is run over the state space (station, arriving line) so
that transfers between lines can be counted, limited and optimised. A binary
heap based priority queue (MinPQ) provides O((V+E) log V) behaviour.
"""

import heapq
import itertools

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")
DEFAULT_MODE = "shortest_distance"

# Penalty (in meters-equivalent) added per transfer in comprehensive mode.
TRANSFER_PENALTY_METERS = 1000.0
# Penalty (in meters-equivalent) added per edge outside the preferred lines.
PREFERENCE_PENALTY_METERS = 2000.0

_KEY_LENGTH = {"shortest_distance": 2, "least_transfer": 3, "comprehensive": 1}


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: List of preferred line names (soft preference).
    """

    def __init__(self, mode=DEFAULT_MODE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class MinPQ:
    """Min priority queue backed by a binary heap (heapq).

    Items are inserted with a comparable key. Ties are broken by insertion
    order, so items themselves never need to be comparable.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, item, key):
        """Insert ``item`` with priority ``key``."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return the item with the smallest key."""
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        _, _, item = heapq.heappop(self._heap)
        return item

    def is_empty(self):
        return not self._heap

    def size(self):
        return len(self._heap)

    def __len__(self):
        return len(self._heap)


class ShortestPath:
    """Dijkstra-based optimal path computation from a single source station.

    Attributes:
        source: Source station number.
        dist_to: dict mapping reachable station number -> travelled distance (meters).
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Source station {source} is not part of the graph")
        self._graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._transfers = {}
        self._best_state = {}
        self._prev = {}
        self._run()

    def _zero_key(self):
        return tuple(0.0 for _ in range(_KEY_LENGTH[self.config.mode]))

    def _edge_cost(self, edge, transfer_inc):
        """Cost increment of traversing ``edge`` according to the query mode."""
        cfg = self.config
        nonpref = 1 if cfg.preferred_lines and edge.line not in cfg.preferred_lines else 0
        if cfg.mode == "least_transfer":
            return (transfer_inc, edge.weight, nonpref)
        if cfg.mode == "comprehensive":
            return (edge.weight + transfer_inc * TRANSFER_PENALTY_METERS
                    + nonpref * PREFERENCE_PENALTY_METERS,)
        return (edge.weight, nonpref)

    def _run(self):
        """Execute Dijkstra over (station, arriving line) states."""
        start = (self.source, "")
        zero = self._zero_key()
        best = {start: zero}
        dist = {start: 0.0}
        transfers = {start: 0}
        prev = {}
        done = set()
        max_transfers = self.config.max_transfers

        pq = MinPQ()
        pq.insert(start, zero)
        while not pq.is_empty():
            state = pq.del_min()
            if state in done:
                continue
            done.add(state)
            station, line = state
            for edge in self._graph.adjacent(station):
                nxt = edge.other(station)
                if nxt == station:
                    continue
                transfer_inc = 1 if line and line != edge.line else 0
                new_transfers = transfers[state] + transfer_inc
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                next_state = (nxt, edge.line)
                if next_state in done:
                    continue
                cost = self._edge_cost(edge, transfer_inc)
                new_key = tuple(a + b for a, b in zip(best[state], cost))
                if next_state not in best or new_key < best[next_state]:
                    best[next_state] = new_key
                    dist[next_state] = dist[state] + edge.weight
                    transfers[next_state] = new_transfers
                    prev[next_state] = (state, edge)
                    pq.insert(next_state, new_key)

        self._prev = prev
        for state, key in best.items():
            station = state[0]
            current = self._best_state.get(station)
            if current is None or key < best[current]:
                self._best_state[station] = state
        for station, state in self._best_state.items():
            self.dist_to[station] = dist[state]
            self._transfers[station] = transfers[state]

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the query constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the optimal path to ``target``.

        Returns:
            (list of station numbers from source to target, list of Edge objects).
            Both lists are empty if the target is unreachable.
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []
        stations = []
        edges = []
        while True:
            stations.append(state[0])
            if state not in self._prev:
                break
            state, edge = self._prev[state][0], self._prev[state][1]
            edges.append(edge)
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line transfers on the optimal path to ``target``."""
        return self._transfers.get(target, 0)
