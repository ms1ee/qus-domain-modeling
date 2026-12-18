"""Shortest path computation (Dijkstra) and route construction.

Modes:
    shortest_distance : minimize total distance in meters (default).
    least_transfer    : minimize the number of transfers, then distance.
    comprehensive     : distance plus a penalty per transfer (composite score).

Optional constraints:
    max_transfers     : routes requiring more transfers are pruned.
    preferred_lines   : edges on other lines receive a small score penalty.
"""

from min_pq import MinPQ
from models import Route, LineSegment, Transfer

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Score penalty (in meters-equivalent) for each transfer in comprehensive mode.
TRANSFER_PENALTY_METERS = 1000.0
# Score weight of one transfer in least_transfer mode (dominates distance).
LEAST_TRANSFER_WEIGHT = 1.0e9
# Score penalty for travelling on a line that is not preferred.
LINE_PREFERENCE_PENALTY_METERS = 200.0


class PathfindingError(Exception):
    """Raised when a path cannot be computed for invalid inputs."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of VALID_MODES (default: shortest_distance).
        max_transfers: maximum allowed transfers, or None for no limit.
        preferred_lines: list of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers cannot be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []


class ShortestPath:
    """Dijkstra single-source shortest paths over a Graph.

    Attributes:
        dist_to: dict node -> travelled distance in meters along the chosen path.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_node(source):
            raise PathfindingError(f"Unknown source node: {source}")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {source: 0.0}
        self.transfers_to = {source: 0}
        self.edge_to = {}
        self._score_to = {source: 0.0}
        self._run()

    def _step_cost(self, edge, is_transfer):
        """Return the score contribution of traversing an edge."""
        cost = edge.weight
        mode = self.config.mode
        if is_transfer:
            if mode == MODE_LEAST_TRANSFER:
                cost += LEAST_TRANSFER_WEIGHT
            elif mode == MODE_COMPREHENSIVE:
                cost += TRANSFER_PENALTY_METERS
        preferred = self.config.preferred_lines
        if preferred and edge.line not in preferred:
            cost += LINE_PREFERENCE_PENALTY_METERS
        return cost

    def _run(self):
        """Run Dijkstra's algorithm using a binary-heap priority queue."""
        pq = MinPQ()
        pq.insert(0.0, self.source)
        settled = set()
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            score_u, u = pq.del_min()
            if u in settled:
                continue
            settled.add(u)

            for edge in self.graph.adjacent(u):
                v = edge.dest
                if v in settled:
                    continue
                # A transfer happens at u when the incoming line differs from the outgoing line.
                is_transfer = u != self.source and self.edge_to[u].line != edge.line
                transfers = self.transfers_to[u] + (1 if is_transfer else 0)
                if max_transfers is not None and transfers > max_transfers:
                    continue
                score = score_u + self._step_cost(edge, is_transfer)
                if v not in self._score_to or score < self._score_to[v]:
                    self._score_to[v] = score
                    self.dist_to[v] = self.dist_to[u] + edge.weight
                    self.transfers_to[v] = transfers
                    self.edge_to[v] = edge
                    pq.insert(score, v)

    def has_path_to(self, target):
        """Return True if the target node is reachable."""
        return target in self.dist_to

    def path_with_edges(self, target):
        """Backtrack the shortest path from target to source.

        The order is the backtracking order (end to start):
            nodes = [target, ..., source]
            edges = [edge entering target, ..., edge leaving source]
            so nodes[i] is entered by edges[i], and edges[i] goes from nodes[i+1] to nodes[i].

        Returns:
            (list of station numbers, list of Edge objects).
            Both lists are empty when the target is unreachable.
        """
        if not self.has_path_to(target):
            return [], []
        nodes = [target]
        edges = []
        node = target
        while node != self.source:
            edge = self.edge_to[node]
            edges.append(edge)
            node = edge.source
            nodes.append(node)
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of transfers on the chosen path to target."""
        return self.transfers_to.get(target, 0)


def build_route(network, nodes, edges, mode):
    """Build a Route object (names, line segments, transfers) from a path.

    Args:
        network: SubwayNetwork providing name_of().
        nodes: station numbers from origin to destination.
        edges: Edge objects along the path, edges[i] goes from nodes[i] to nodes[i+1].
        mode: the query mode used.
    """
    names = [network.name_of(node) for node in nodes]
    segments = []
    transfers = []

    if edges:
        current_line = edges[0].line
        current_stations = [names[0]]
        for index, edge in enumerate(edges):
            if edge.line != current_line:
                segments.append(LineSegment(current_line, current_stations))
                transfers.append(
                    Transfer(station_name=names[index], from_line=current_line, to_line=edge.line)
                )
                current_line = edge.line
                current_stations = [names[index]]
            current_stations.append(names[index + 1])
        segments.append(LineSegment(current_line, current_stations))

    lines_used = []
    for segment in segments:
        if segment.line not in lines_used:
            lines_used.append(segment.line)

    total_distance = float(sum(edge.distance for edge in edges))
    return Route(
        total_distance_meters=total_distance,
        mode=mode,
        transfer_count=len(transfers),
        station_sequence=names,
        line_segments=segments,
        transfers=transfers,
        lines_used=lines_used,
    )


def find_route(network, origin_name, destination_name, config=None):
    """Find the optimal route between two stations by name.

    Returns:
        Route (origin-to-destination order) or None if no route satisfies the constraints.

    Raises:
        PathfindingError: if either station name is unknown.
    """
    config = config or PathfindingConfig()
    try:
        source = network.number_of(origin_name)
        target = network.number_of(destination_name)
    except KeyError as exc:
        raise PathfindingError(f"Unknown station: {exc.args[0]}") from exc

    shortest = ShortestPath(network.graph, source, config)
    if not shortest.has_path_to(target):
        return None
    # Backtracking yields end-to-start order; reverse both lists for origin-to-destination.
    nodes, edges = shortest.path_with_edges(target)
    nodes.reverse()
    edges.reverse()
    return build_route(network, nodes, edges, config.mode)
