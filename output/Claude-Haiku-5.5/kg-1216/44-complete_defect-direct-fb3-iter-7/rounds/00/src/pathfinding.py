"""Path calculation based on Dijkstra's algorithm.

The search runs over states ``(station_number, arrival_line)``. Moving along an
edge whose line differs from the arrival line counts as one transfer. This
models multi-line interchange stations naturally: a station shared by several
lines can be left on any of them, and each line change is counted as a transfer.

Supported modes:
    shortest_distance -- minimise total travelled distance (meters).
    least_transfer    -- minimise the number of transfers, then distance.
    comprehensive     -- minimise distance plus a penalty per transfer.

Soft line preference: when preferred lines are configured, every edge on a
non-preferred line adds ``NON_PREFERRED_LINE_PENALTY_METERS`` to the search cost
(the reported distance remains the true travelled distance).
"""

from collections import namedtuple

from min_pq import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Penalty (in equivalent meters) added per transfer in comprehensive mode.
TRANSFER_PENALTY_METERS = 1500.0
# Penalty (in equivalent meters) per edge not on a preferred line.
NON_PREFERRED_LINE_PENALTY_METERS = 500.0

_SearchState = namedtuple("_SearchState", ["cost", "dist", "eff", "transfers", "prev", "edge"])


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode {mode!r}; expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])

    def __repr__(self):
        return (f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
                f"preferred_lines={self.preferred_lines!r})")


class ShortestPath:
    """Single-source shortest path computation using Dijkstra's algorithm.

    The computation runs in the constructor. Complexity is O((V+E) log V) for the
    usual single-line-state graph, where the heap is the ``MinPQ`` priority queue.

    Attributes:
        dist_to: dict mapping reachable station numbers to the travelled distance
            (meters) of the chosen path from the source.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Source station {source!r} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self._states = {}        # state -> _SearchState
        self._best_state = {}    # station number -> best state reaching it
        self._run()

    # ----- cost model --------------------------------------------------------
    def _cost(self, eff, transfers):
        """Map accumulated effective distance and transfer count to a comparable cost."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, eff)
        if mode == MODE_COMPREHENSIVE:
            return (eff + transfers * TRANSFER_PENALTY_METERS, 0)
        return (eff, 0)

    # ----- Dijkstra ----------------------------------------------------------
    def _run(self):
        cfg = self.config
        start = (self.source, None)
        start_cost = self._cost(0.0, 0)
        self._states[start] = _SearchState(start_cost, 0, 0.0, 0, None, None)

        pq = MinPQ()
        pq.insert(start_cost, start)
        settled = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)

            info = self._states[state]
            vertex, line = state
            for edge in self.graph.adj(vertex):
                nxt = edge.other(vertex)
                if nxt == vertex:
                    continue

                new_transfers = info.transfers
                if line is not None and edge.line != line:
                    new_transfers += 1
                if cfg.max_transfers is not None and new_transfers > cfg.max_transfers:
                    continue

                penalty = 0.0
                if cfg.preferred_lines and edge.line not in cfg.preferred_lines:
                    penalty = NON_PREFERRED_LINE_PENALTY_METERS

                new_dist = info.dist + edge.weight
                new_eff = info.eff + edge.weight + penalty
                next_state = (nxt, edge.line)
                if next_state in settled:
                    continue

                new_cost = self._cost(new_eff, new_transfers)
                existing = self._states.get(next_state)
                if existing is None or new_cost < existing.cost:
                    self._states[next_state] = _SearchState(
                        new_cost, new_dist, new_eff, new_transfers, state, edge)
                    pq.insert(new_cost, next_state)

        # Select the best arrival state for every reachable station.
        for state, info in self._states.items():
            vertex = state[0]
            current = self._best_state.get(vertex)
            if current is None or info.cost < self._states[current].cost:
                self._best_state[vertex] = state

        # The source is always reached by the start state at zero cost.
        self._best_state[self.source] = start

        for vertex, state in self._best_state.items():
            self.dist_to[vertex] = self._states[state].dist

    # ----- public queries ----------------------------------------------------
    def has_path_to(self, target):
        """Return True if ``target`` is reachable from the source."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the path to ``target`` as ``(station_numbers, edges)``.

        ``station_numbers`` runs from the source to the target inclusive;
        ``edges`` contains the edges traversed between consecutive stations.
        Returns ``([], [])`` if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        vertices = []
        edges = []
        while state is not None:
            info = self._states[state]
            vertices.append(state[0])
            if info.edge is not None:
                edges.append(info.edge)
            state = info.prev
        vertices.reverse()
        edges.reverse()
        return vertices, edges

    def get_transfer_count(self, target):
        """Return the number of line transfers on the path to ``target``.

        Returns 0 if the target is unreachable.
        """
        if target not in self._best_state:
            return 0
        return self._states[self._best_state[target]].transfers
