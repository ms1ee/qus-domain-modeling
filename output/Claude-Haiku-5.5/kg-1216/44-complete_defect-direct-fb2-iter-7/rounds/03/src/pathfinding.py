"""Shortest path computation over the subway network.

Dijkstra's algorithm runs over states (station, line of the arriving segment)
so that line changes (transfers) can be counted and constrained. Edge
weights are the physical distances in meters. The priority queue is the
binary heap MinPQ, giving O((V + E) log V) behaviour.

Supported modes:
    shortest_distance: minimise total distance.
    least_transfer:    minimise the number of transfers, then distance.
    comprehensive:     minimise distance plus a penalty per transfer.

Line preference is a soft constraint: segments on lines outside the preferred
set receive a fixed penalty, so preferred lines are chosen when reasonable.
"""

from priority_queue import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)
DEFAULT_MODE = MODE_SHORTEST_DISTANCE

# Extra cost (in meter-equivalents) per transfer in comprehensive mode.
TRANSFER_PENALTY_METERS = 1000
# Extra cost (in meters) for each segment outside the preferred lines.
PREFERENCE_PENALTY_METERS = 2000


class NoRouteError(Exception):
    """Raised when no path satisfies the query constraints."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of MODES.
        max_transfers: maximum allowed number of transfers, or None for no limit.
        preferred_lines: list of preferred line names (may be empty).
    """

    def __init__(self, mode=DEFAULT_MODE, max_transfers=None, preferred_lines=None):
        if mode not in MODES:
            raise ValueError(f"unknown mode '{mode}', expected one of {', '.join(MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class _Record:
    """Best known label for a search state."""

    __slots__ = ("key", "meters", "transfers", "prev", "edge")

    def __init__(self, key, meters, transfers, prev, edge):
        self.key = key            # tuple used for ordering in the queue
        self.meters = meters      # accumulated real distance in meters
        self.transfers = transfers
        self.prev = prev          # previous state, None for the source
        self.edge = edge          # edge used to arrive, None for the source


class ShortestPath:
    """Single-source shortest path search using Dijkstra's algorithm.

    Attributes:
        dist_to: dict station number -> total distance in meters of the best path.
        transfers_to: dict station number -> number of transfers on the best path.
    """

    def __init__(self, graph, source, config=None):
        """Run the search from ``source``.

        Args:
            graph: models.Graph instance.
            source: station number of the starting station.
            config: PathfindingConfig (defaults to shortest-distance mode).

        Raises:
            ValueError: if the source is not a vertex of the graph.
        """
        if not graph.has_vertex(source):
            raise ValueError(f"unknown source station number {source}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self.transfers_to = {}
        self._settled = {}      # state -> _Record (finalised labels)
        self._best_state = {}   # station number -> best state at that station
        self._run()

    def _make_key(self, meters, transfers, penalty):
        """Build the ordering key for a label according to the configured mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, meters + penalty)
        if mode == MODE_COMPREHENSIVE:
            return (meters + penalty + transfers * TRANSFER_PENALTY_METERS,)
        return (meters + penalty,)

    def _run(self):
        """Execute Dijkstra's algorithm over (station, arriving line) states."""
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        start_state = (self.source, None)
        start_record = _Record(self._make_key(0, 0, 0), 0, 0, None, None)
        best = {start_state: start_record}

        queue = MinPQ()
        queue.insert(start_record.key, start_state)

        while not queue.is_empty():
            _, state = queue.del_min()
            if state in self._settled:
                continue
            record = best[state]
            self._settled[state] = record

            node, line_in = state
            for edge in self.graph.adj(node):
                next_node = edge.other(node)
                transfers = record.transfers
                if line_in is not None and edge.line != line_in:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue
                next_state = (next_node, edge.line)
                if next_state in self._settled:
                    continue
                meters = record.meters + edge.weight
                penalty = PREFERENCE_PENALTY_METERS if preferred and edge.line not in preferred else 0
                key = self._make_key(meters, transfers, penalty)
                current = best.get(next_state)
                if current is None or key < current.key:
                    best[next_state] = _Record(key, meters, transfers, state, edge)
                    queue.insert(key, next_state)

        # Pick the best settled state for every station.
        for state, record in self._settled.items():
            node = state[0]
            current = self._best_state.get(node)
            if current is None or record.key < self._settled[current].key:
                self._best_state[node] = state
                self.dist_to[node] = record.meters
                self.transfers_to[node] = record.transfers

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the query constraints."""
        return target in self._best_state

    def distance_to(self, target):
        """Return the distance in meters to ``target`` (infinity if unreachable)."""
        return self.dist_to.get(target, float("inf"))

    def get_transfer_count(self, target):
        """Return the number of transfers on the best path to ``target``.

        Returns 0 if the target is unreachable.
        """
        return self.transfers_to.get(target, 0)

    def path_with_edges(self, target):
        """Return the best path to ``target`` as (stations, edges).

        Returns:
            (list of station numbers from source to target, list of Edge objects
            traversed in order). Both lists are empty if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        nodes = []
        edges = []
        while True:
            record = self._settled[state]
            nodes.append(state[0])
            if record.prev is None:
                break
            edges.append(record.edge)
            state = record.prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges


class RouteResult:
    """Result of a route query expressed in station names.

    Attributes:
        stations: list of station names from start to end.
        edges: list of Edge objects traversed in order.
    """

    def __init__(self, stations, edges):
        self.stations = stations
        self.edges = edges


def find_route(network, start_name, end_name, config=None):
    """Compute the best route between two official station names.

    Raises:
        StationNotFoundError: if a station name is unknown.
        NoRouteError: if no route satisfies the constraints.
    """
    start = network.get_station_number(start_name)
    end = network.get_station_number(end_name)
    search = ShortestPath(network.graph, start, config)
    if not search.has_path_to(end):
        raise NoRouteError(
            f"no route found from '{start_name}' to '{end_name}' under the current settings"
        )
    numbers, edges = search.path_with_edges(end)
    stations = [network.get_station_name(n) for n in numbers]
    return RouteResult(stations, edges)
