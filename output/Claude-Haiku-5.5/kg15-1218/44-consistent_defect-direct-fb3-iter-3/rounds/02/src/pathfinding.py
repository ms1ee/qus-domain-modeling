"""Shortest path computation (Dijkstra's algorithm) and route queries.

Search is carried out over states ``(station_number, arriving_line)`` so that
line changes (transfers) can be counted exactly while still using Dijkstra's
algorithm. Per-station results are exposed through ``ShortestPath``.

Supported modes:
    shortest_distance -- minimise total distance (meters).
    least_transfer    -- minimise the number of transfers, then distance.
    comprehensive     -- minimise distance plus a fixed penalty per transfer.

Path order: ``ShortestPath.path_with_edges`` returns the path in travel order
(source first, target last). ``edges[i]`` runs from ``stations[i]`` to
``stations[i + 1]``.
"""

from dataclasses import dataclass, field

from min_pq import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Distance-equivalent penalty (meters) charged for every transfer in comprehensive mode.
TRANSFER_PENALTY_M = 1500
# Distance-equivalent penalty (meters) charged for every segment on a non-preferred line.
PREFERENCE_PENALTY_M = 300


class NoRouteError(Exception):
    """Raised when no path exists between two stations under the constraints."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of ``MODES``.
        max_transfers: maximum allowed number of transfers (None = unlimited).
        preferred_lines: list of preferred line names (empty = no preference).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []
        self.validate()

    def validate(self):
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in MODES:
            raise ValueError(f"unknown mode '{self.mode}', expected one of {MODES}")
        if self.max_transfers is not None:
            if not isinstance(self.max_transfers, int) or self.max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")

    def copy_with_mode(self, mode):
        """Return a copy of this configuration using another mode."""
        return PathfindingConfig(mode, self.max_transfers, self.preferred_lines)


def transfer_points(stations, edges):
    """Locate transfers along a path given in travel order.

    Args:
        stations: station numbers in travel order (source -> target).
        edges: edges in travel order, ``edges[i]`` runs stations[i] -> stations[i+1].

    Returns:
        list of ``(station_number, from_line, to_line)`` in travel order.
    """
    points = []
    for i in range(1, len(edges)):
        if edges[i - 1].line != edges[i].line:
            points.append((stations[i], edges[i - 1].line, edges[i].line))
    return points


class ShortestPath:
    """Dijkstra-based shortest path search from a single source station.

    Attributes:
        dist_to: dict station number -> metres travelled along the best path.
    """

    def __init__(self, graph, source, config=None):
        if config is None:
            config = PathfindingConfig()
        config.validate()
        self.graph = graph
        self.source = source
        self.config = config
        self.dist_to = {}
        self._key = {}         # state -> cost key (smaller is better)
        self._dist = {}        # state -> metres
        self._transfers = {}   # state -> transfers
        self._penalty = {}     # state -> preference penalty (metres)
        self._pred = {}        # state -> (previous_state, edge) or None
        self._best_state = {}  # station -> best state reaching it
        self._run()

    def _cost_key(self, dist, transfers, penalty):
        """Build the lexicographic cost key for the configured mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, dist + penalty)
        if mode == MODE_COMPREHENSIVE:
            return (dist + penalty + TRANSFER_PENALTY_M * transfers, transfers)
        return (dist + penalty, transfers)

    def _set_state(self, state, dist, transfers, penalty, pred, key=None):
        if key is None:
            key = self._cost_key(dist, transfers, penalty)
        self._key[state] = key
        self._dist[state] = dist
        self._transfers[state] = transfers
        self._penalty[state] = penalty
        self._pred[state] = pred

    def _run(self):
        """Execute Dijkstra's algorithm and fill in the result tables."""
        start = (self.source, None)
        self._set_state(start, 0, 0, 0, None)

        pq = MinPQ()
        pq.insert(self._key[start], start)
        max_tr = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        while not pq.is_empty():
            key, state = pq.del_min()
            if key != self._key[state]:
                continue  # stale queue entry
            node, line = state
            for edge in self.graph.adjacent(node):
                transfer = 1 if (line is not None and edge.line != line) else 0
                new_tr = self._transfers[state] + transfer
                if max_tr is not None and new_tr > max_tr:
                    continue
                penalty = self._penalty[state]
                if preferred and edge.line not in preferred:
                    penalty += PREFERENCE_PENALTY_M
                new_dist = self._dist[state] + edge.weight
                new_state = (edge.dest, edge.line)
                new_key = self._cost_key(new_dist, new_tr, penalty)
                if new_state not in self._key or new_key < self._key[new_state]:
                    self._set_state(new_state, new_dist, new_tr, penalty,
                                    (state, edge), new_key)
                    pq.insert(new_key, new_state)

        for state, key in self._key.items():
            node = state[0]
            best = self._best_state.get(node)
            if best is None or key < self._key[best]:
                self._best_state[node] = state
        for node, state in self._best_state.items():
            self.dist_to[node] = self._dist[state]

    def has_path_to(self, target):
        """Return True if ``target`` is reachable from the source."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Reconstruct the best path from the source to ``target``.

        Returns:
            (stations, edges): station numbers and traversed edges in travel
            order. Starts with the source and ends with the target;
            ``edges[i]`` runs from ``stations[i]`` to ``stations[i + 1]``.

        Raises:
            NoRouteError: if the target is unreachable.
        """
        if target not in self._best_state:
            raise NoRouteError(f"no route to station {target}")
        state = self._best_state[target]
        stations = []
        edges = []
        while True:
            stations.append(state[0])
            pred = self._pred[state]
            if pred is None:
                break
            prev_state, edge = pred
            edges.append(edge)
            state = prev_state
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the best path to ``target``."""
        stations, edges = self.path_with_edges(target)
        return len(transfer_points(stations, edges))


@dataclass
class Route:
    """Result of a route query.

    Attributes:
        source: origin station number.
        target: destination station number.
        stations: station numbers in travel order (source -> target).
        edges: traversed edges in travel order.
        distance_m: total distance in meters.
        transfer_count: number of transfers.
        mode: the query mode used.
    """

    source: int
    target: int
    stations: list = field(default_factory=list)
    edges: list = field(default_factory=list)
    distance_m: int = 0
    transfer_count: int = 0
    mode: str = MODE_SHORTEST_DISTANCE

    def forward_stations(self):
        """Station numbers in travel order (start -> end)."""
        return list(self.stations)

    def forward_edges(self):
        """Edges in travel order (start -> end)."""
        return list(self.edges)


def find_route(network, source, target, config=None):
    """Compute the best route between two station numbers.

    Args:
        network: a ``SubwayNetwork`` instance.
        source: origin station number.
        target: destination station number.
        config: ``PathfindingConfig`` (defaults to shortest-distance mode).

    Returns:
        Route: the computed route.

    Raises:
        NoRouteError: if no route satisfies the constraints.
    """
    if config is None:
        config = PathfindingConfig()
    search = ShortestPath(network.graph, source, config)
    stations, edges = search.path_with_edges(target)
    distance = sum(edge.weight for edge in edges)
    transfers = len(transfer_points(stations, edges))
    return Route(
        source=source,
        target=target,
        stations=stations,
        edges=edges,
        distance_m=int(round(distance)),
        transfer_count=transfers,
        mode=config.mode,
    )


def _config_for_mode(config, mode):
    if config is None:
        config = PathfindingConfig()
    return config.copy_with_mode(mode)


def find_shortest_distance_path(network, source, target, config=None):
    """Route minimising total distance."""
    return find_route(network, source, target,
                      _config_for_mode(config, MODE_SHORTEST_DISTANCE))


def find_least_transfer_path(network, source, target, config=None):
    """Route minimising the number of transfers (distance as tie-breaker)."""
    return find_route(network, source, target,
                      _config_for_mode(config, MODE_LEAST_TRANSFER))


def find_comprehensive_path(network, source, target, config=None):
    """Route balancing distance and transfers with a composite score."""
    return find_route(network, source, target,
                      _config_for_mode(config, MODE_COMPREHENSIVE))


def find_path_by_mode(network, source, target, config=None):
    """Dispatch to the query function matching ``config.mode``."""
    if config is None:
        config = PathfindingConfig()
    if config.mode == MODE_LEAST_TRANSFER:
        return find_least_transfer_path(network, source, target, config)
    if config.mode == MODE_COMPREHENSIVE:
        return find_comprehensive_path(network, source, target, config)
    return find_shortest_distance_path(network, source, target, config)
