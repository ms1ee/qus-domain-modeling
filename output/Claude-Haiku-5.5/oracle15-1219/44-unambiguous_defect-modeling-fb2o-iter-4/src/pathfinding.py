"""Shortest-path computation on the subway graph using Dijkstra's algorithm.

The search runs over states ``(station_number, arriving_line)`` so that line
changes (transfers) can be counted and penalised exactly. Edge weights are the
physical distances in meters; depending on the query mode additional costs are
added:

* ``shortest_distance``  : cost = distance (meters)
* ``least_transfer``     : cost = transfers * LEAST_TRANSFER_WEIGHT + distance
* ``comprehensive``      : cost = distance + transfers * TRANSFER_PENALTY_METERS

When ``preferred_lines`` is configured, edges that do not belong to a preferred
line receive LINE_PREFERENCE_PENALTY_METERS. ``max_transfers`` prunes any
search branch that would exceed the limit.

The priority queue is the heap-based MinPQ, giving O((V+E) log V) behaviour.
"""

from models import normalize_line_name
from minpq import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

TRANSFER_PENALTY_METERS = 2000.0
LEAST_TRANSFER_WEIGHT = 1.0e9
LINE_PREFERENCE_PENALTY_METERS = 500.0


class PathNotFoundError(Exception):
    """Raised when no path satisfies the constraints between two stations."""


class PathfindingConfig:
    """Configuration of a path query."""

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unsupported mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        if isinstance(preferred_lines, str):
            preferred_lines = [preferred_lines]
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = [
            str(line).strip() for line in (preferred_lines or []) if str(line).strip()
        ]


class ShortestPath:
    """Dijkstra-based single-source shortest path over a subway Graph.

    Attributes:
        dist_to: mapping station number -> travelled distance (meters) of the
                 best path found from the source to that station.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_node(source):
            raise ValueError(f"unknown source station number: {source!r}")
        self._graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self._preferred_keys = {
            normalize_line_name(line) for line in self.config.preferred_lines
        }
        self.dist_to = {}
        self._best_state = {}
        self._info = {}      # state -> (scalar cost, meters, transfers)
        self._parent = {}    # state -> (previous_state, edge) or None
        self._search()

    # ----- search ----------------------------------------------------------
    def _increment(self, edge, transfer):
        """Scalar cost added when traversing ``edge``."""
        cost = edge.distance
        if self._preferred_keys and normalize_line_name(edge.line) not in self._preferred_keys:
            cost += LINE_PREFERENCE_PENALTY_METERS
        if transfer:
            if self.config.mode == MODE_LEAST_TRANSFER:
                cost += LEAST_TRANSFER_WEIGHT
            elif self.config.mode == MODE_COMPREHENSIVE:
                cost += TRANSFER_PENALTY_METERS
        return cost

    def _search(self):
        """Run Dijkstra's algorithm over (station, line) states."""
        max_transfers = self.config.max_transfers
        start = (self.source, None)
        self._info[start] = (0.0, 0.0, 0)
        self._parent[start] = None

        pq = MinPQ()
        pq.insert(0.0, start)
        settled = set()

        while not pq.is_empty():
            cost, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            node, line = state
            _, meters, transfers = self._info[state]

            # The first settled state of a node is its optimal one.
            if node not in self.dist_to:
                self.dist_to[node] = meters
                self._best_state[node] = state

            for edge in self._graph.adjacent(node):
                nxt = edge.other_end(node)
                transfer = line is not None and edge.line != line
                new_transfers = transfers + (1 if transfer else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                nstate = (nxt, edge.line)
                if nstate in settled:
                    continue
                new_cost = cost + self._increment(edge, transfer)
                old = self._info.get(nstate)
                if old is None or new_cost < old[0]:
                    self._info[nstate] = (new_cost, meters + edge.distance, new_transfers)
                    self._parent[nstate] = (state, edge)
                    pq.insert(new_cost, nstate)

    # ----- queries ---------------------------------------------------------
    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the constraints."""
        return target in self._best_state

    def distance_to(self, target):
        """Return the travelled distance (meters) to ``target``."""
        if target not in self.dist_to:
            raise PathNotFoundError(f"no path to station {target!r}")
        return self.dist_to[target]

    def path_with_edges(self, target):
        """Return ``(station_numbers, edges)`` for the path source -> target.

        ``station_numbers`` has one more element than ``edges``.
        """
        if target not in self._best_state:
            raise PathNotFoundError(f"no path to station {target!r}")
        state = self._best_state[target]
        nodes = []
        edges = []
        while True:
            nodes.append(state[0])
            parent = self._parent[state]
            if parent is None:
                break
            prev_state, edge = parent
            edges.append(edge)
            state = prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes along the path to ``target``."""
        _, edges = self.path_with_edges(target)
        transfers = 0
        for previous, current in zip(edges, edges[1:]):
            if previous.line != current.line:
                transfers += 1
        return transfers
