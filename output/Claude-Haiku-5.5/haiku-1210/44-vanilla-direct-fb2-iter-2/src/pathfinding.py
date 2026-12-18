"""Shortest-path computation on the subway graph using Dijkstra's algorithm.

The search runs over states ``(station, arriving_line, transfers)``. Keeping the
arriving line in the state makes transfer detection exact at interchange
stations; the transfer counter is only part of the state when a maximum
transfer limit is configured.
"""

from __future__ import annotations

from priority_queue import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Comprehensive mode: about 5 minutes of transfer time, expressed in meters
# using the 1.5 minutes-per-kilometer travel-time assumption.
TRANSFER_TIME_PENALTY_M = 5.0 * 1000.0 / 1.5
# Least-transfer mode: transfers dominate, distance breaks ties.
LEAST_TRANSFER_WEIGHT = 1.0e9
# Soft penalty for riding a line that is not in the preference list.
LINE_PREFERENCE_PENALTY_M = 1000.0


class PathNotFoundError(Exception):
    """Raised when no path satisfies the query constraints."""


class PathfindingConfig:
    """Query configuration.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum allowed transfers, or None for no limit.
        preferred_lines: list of preferred line names (soft preference).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None and (
            not isinstance(max_transfers, int) or isinstance(max_transfers, bool) or max_transfers < 0
        ):
            raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])

    def transfer_cost(self):
        """Extra cost (in meters-equivalent) charged for every transfer."""
        if self.mode == MODE_LEAST_TRANSFER:
            return LEAST_TRANSFER_WEIGHT
        if self.mode == MODE_COMPREHENSIVE:
            return TRANSFER_TIME_PENALTY_M
        return 0.0

    def edge_cost(self, edge, transfer):
        """Return the Dijkstra cost of traversing ``edge``."""
        cost = float(edge.distance)
        if transfer:
            cost += self.transfer_cost()
        if self.preferred_lines and edge.line not in self.preferred_lines:
            cost += LINE_PREFERENCE_PENALTY_M
        return cost


class _Label:
    """Best known information for a search state."""

    __slots__ = ("cost", "distance", "prev", "edge")

    def __init__(self, cost, distance, prev, edge):
        self.cost = cost
        self.distance = distance
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Dijkstra-based single-source shortest path computation.

    Attributes:
        dist_to: dict mapping station number to the actual distance (meters)
            of the best path found to that station.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Source station {source} is not part of the graph")
        self._graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._labels = {}
        self._best_state = {}
        self._run()

    def _run(self):
        cfg = self.config
        track_transfers = cfg.max_transfers is not None
        start = (self.source, None, 0)
        self._labels[start] = _Label(0.0, 0, None, None)

        pq = MinPQ()
        pq.insert(0.0, start)
        settled = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            label = self._labels[state]
            station, line, transfers = state

            for edge in self._graph.adj(station):
                nxt = edge.other(station)
                transfer = line is not None and edge.line != line
                new_transfers = transfers + 1 if (transfer and track_transfers) else transfers
                if track_transfers and new_transfers > cfg.max_transfers:
                    continue
                nstate = (nxt, edge.line, new_transfers)
                if nstate in settled:
                    continue
                new_cost = label.cost + cfg.edge_cost(edge, transfer)
                old = self._labels.get(nstate)
                if old is None or new_cost < old.cost:
                    self._labels[nstate] = _Label(
                        new_cost, label.distance + edge.distance, state, edge
                    )
                    pq.insert(new_cost, nstate)

        # Choose the cheapest state for every reachable station.
        for state, label in self._labels.items():
            station = state[0]
            current = self._best_state.get(station)
            if current is None or label.cost < self._labels[current].cost:
                self._best_state[station] = state
        self.dist_to = {
            station: self._labels[state].distance for station, state in self._best_state.items()
        }

    # ----- public API -----------------------------------------------------
    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the configured constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return ``(stations, edges)`` from the source to ``target``.

        ``stations`` contains station numbers in order (source first). ``edges``
        contains the traversed edges in order. Both lists are empty when the
        target is unreachable.
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []
        stations, edges = [], []
        current = state
        while current is not None:
            label = self._labels[current]
            stations.append(current[0])
            if label.edge is not None:
                edges.append(label.edge)
            current = label.prev
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to ``target`` (0 if unreachable)."""
        _, edges = self.path_with_edges(target)
        return sum(1 for a, b in zip(edges, edges[1:]) if a.line != b.line)
