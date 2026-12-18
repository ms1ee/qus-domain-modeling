"""Shortest path computation on the subway graph using Dijkstra's algorithm.

The search runs over states (station, line-of-arrival). This lets the
algorithm count line changes exactly, which is required for the
least_transfer and comprehensive modes and for the max_transfers limit.

Modes:
    shortest_distance : minimise total distance in meters.
    least_transfer    : minimise transfers first, then distance.
    comprehensive     : distance plus a penalty per transfer.

Line preference: edges on lines not listed in preferred_lines receive a
fixed penalty, so the search favours the preferred lines when possible.
"""

from dataclasses import dataclass

from errors import PathNotFoundError
from priority_queue import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Cost constants, expressed in meter-equivalents.
COMPREHENSIVE_TRANSFER_COST_M = 1000.0
LEAST_TRANSFER_WEIGHT = 1e9
PREFERENCE_PENALTY_M = 300.0


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum allowed line transfers, or None for no limit.
        preferred_lines: list of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []

    def __repr__(self):
        return (
            f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
            f"preferred_lines={self.preferred_lines!r})"
        )


class ShortestPath:
    """Dijkstra-based shortest path search from a single source station.

    Attributes:
        graph: the Graph being searched.
        source: station number of the start.
        config: PathfindingConfig in effect.
        dist_to: dict station number -> actual travelled distance in meters
            along the optimal path found for that station.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"source vertex {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        # State -> data. A state is (station number, line of the arriving edge).
        self._cost = {}
        self._real = {}
        self._trans = {}
        self._prev = {}
        self._best = {}
        self._run()

    def _edge_cost(self, edge, transfer_increment):
        """Compute the search cost of traversing an edge."""
        mode = self.config.mode
        cost = float(edge.distance)
        if mode == MODE_LEAST_TRANSFER:
            cost += LEAST_TRANSFER_WEIGHT * transfer_increment
        elif mode == MODE_COMPREHENSIVE:
            cost += COMPREHENSIVE_TRANSFER_COST_M * transfer_increment
        preferred = self.config.preferred_lines
        if preferred and edge.line not in preferred:
            cost += PREFERENCE_PENALTY_M
        return cost

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line) states."""
        start = (self.source, None)
        self._cost[start] = 0.0
        self._real[start] = 0
        self._trans[start] = 0
        self._prev[start] = None

        pq = MinPQ()
        seq = 0
        pq.insert((0.0, seq, start))
        done = set()
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            _, _, state = pq.del_min()
            if state in done:
                continue
            done.add(state)
            vertex, line_in = state
            trans_in = self._trans[state]
            dist_in = self._real[state]
            cost_in = self._cost[state]

            for edge in self.graph.adjacent(vertex):
                nxt_vertex = edge.other(vertex)
                increment = 1 if (line_in is not None and edge.line != line_in) else 0
                transfers = trans_in + increment
                if max_transfers is not None and transfers > max_transfers:
                    continue
                nxt = (nxt_vertex, edge.line)
                if nxt in done:
                    continue
                new_cost = cost_in + self._edge_cost(edge, increment)
                if nxt not in self._cost or new_cost < self._cost[nxt]:
                    self._cost[nxt] = new_cost
                    self._real[nxt] = dist_in + edge.distance
                    self._trans[nxt] = transfers
                    self._prev[nxt] = (state, edge)
                    seq += 1
                    pq.insert((new_cost, seq, nxt))

        for state in self._cost:
            vertex = state[0]
            current = self._best.get(vertex)
            if current is None or self._cost[state] < self._cost[current]:
                self._best[vertex] = state
        self.dist_to = {v: self._real[s] for v, s in self._best.items()}

    def has_path(self, target):
        """Return True if the target station is reachable under the constraints."""
        return target in self._best

    def distance_to(self, target):
        """Return the travelled distance in meters to the target station."""
        self._require(target)
        return self.dist_to[target]

    def get_transfer_count(self, target):
        """Return the number of line transfers on the path to the target."""
        state = self._require(target)
        return self._trans[state]

    def path_with_edges(self, target):
        """Return the station numbers and edges of the path to the target.

        Returns:
            (vertices, edges) where vertices has length len(edges) + 1, the
            first element is the source and the last element is the target.
        """
        state = self._require(target)
        vertices = []
        edges = []
        while True:
            vertices.append(state[0])
            prev = self._prev[state]
            if prev is None:
                break
            prev_state, edge = prev
            edges.append(edge)
            state = prev_state
        vertices.reverse()
        edges.reverse()
        return vertices, edges

    def _require(self, target):
        """Return the best state for target or raise PathNotFoundError."""
        if target not in self._best:
            raise PathNotFoundError(f"no path to station {target} under current constraints")
        return self._best[target]


@dataclass
class Route:
    """A computed route with derived details.

    Attributes:
        start, end: official station names.
        mode: query mode used.
        stations: ordered list of station names from start to end.
        edges: list of Edge objects along the route.
        distance_m: total distance in meters.
        transfer_count: number of line transfers.
        transfers: list of dicts {"station", "from_line", "to_line"}.
        segments: list of dicts {"line", "stations"} describing each ride segment.
        lines: ordered list of distinct line names used.
    """

    start: str
    end: str
    mode: str
    stations: list
    edges: list
    distance_m: int
    transfer_count: int
    transfers: list
    segments: list
    lines: list


def _build_details(names, edges):
    """Derive transfers, ride segments and the line list from a path."""
    transfers = []
    segments = []
    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)
    if edges:
        seg_line = edges[0].line
        seg_stations = [names[0], names[1]]
        for i in range(1, len(edges)):
            edge = edges[i]
            if edge.line != edges[i - 1].line:
                transfers.append(
                    {
                        "station": names[i],
                        "from_line": edges[i - 1].line,
                        "to_line": edge.line,
                    }
                )
                segments.append({"line": seg_line, "stations": seg_stations})
                seg_line = edge.line
                seg_stations = [names[i]]
            seg_stations.append(names[i + 1])
        segments.append({"line": seg_line, "stations": seg_stations})
    return transfers, segments, lines


def query_route(network, start_name, end_name, config=None):
    """Compute the route between two stations of a SubwayNetwork.

    Args:
        network: SubwayNetwork providing graph and name/number mapping.
        start_name: official starting station name.
        end_name: official ending station name.
        config: PathfindingConfig, defaults to shortest-distance mode.

    Returns:
        A Route instance.

    Raises:
        StationNotFoundError: if a station name is unknown.
        PathNotFoundError: if no route satisfies the constraints.
    """
    config = config if config is not None else PathfindingConfig()
    source = network.number_of(start_name)
    target = network.number_of(end_name)
    search = ShortestPath(network.graph, source, config)
    if not search.has_path(target):
        raise PathNotFoundError(
            f"no route found between '{start_name}' and '{end_name}' under current constraints"
        )
    vertices, edges = search.path_with_edges(target)
    names = [network.name_of(v) for v in vertices]
    transfer_count = search.get_transfer_count(target)
    if config.max_transfers is not None and transfer_count > config.max_transfers:
        raise PathNotFoundError(
            f"no route found between '{start_name}' and '{end_name}' "
            f"within {config.max_transfers} transfer(s)"
        )
    transfers, segments, lines = _build_details(names, edges)
    distance_m = sum(edge.distance for edge in edges)
    return Route(
        start=names[0],
        end=names[-1],
        mode=config.mode,
        stations=names,
        edges=edges,
        distance_m=distance_m,
        transfer_count=transfer_count,
        transfers=transfers,
        segments=segments,
        lines=lines,
    )
