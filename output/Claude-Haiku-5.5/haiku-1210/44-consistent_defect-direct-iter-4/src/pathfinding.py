"""Shortest path computation with Dijkstra's algorithm.

The search runs over station nodes. Each label carries the cumulative
distance, transfer count and non-preferred-line count of the best path found,
so that transfers and line preferences can be included in the cost function.
"""

from minpq import MinPQ
from fare_calculator import calculate_estimated_time

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")

# Penalty applied per edge that is not on a preferred line (only when preferences are set).
NON_PREFERRED_PENALTY_M = 500
NON_PREFERRED_PENALTY_MIN = 2.0


class NoPathError(Exception):
    """Raised when no path exists to the requested target."""


class PathfindingConfig:
    """Configuration for path queries.

    Attributes:
        mode: one of 'shortest_distance', 'least_transfer', 'comprehensive'.
        max_transfers: maximum allowed transfers, or None for no limit.
        preferred_lines: list of preferred line names (may be empty).
    """

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])
        self._validate()

    def _validate(self):
        if self.mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{self.mode}'; choose from {', '.join(VALID_MODES)}")
        if self.max_transfers is not None:
            if isinstance(self.max_transfers, bool) or not isinstance(self.max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if self.max_transfers < 0:
                raise ValueError("max_transfers must not be negative")


class ShortestPath:
    """Dijkstra-based shortest path computation from a single source station.

    Attributes:
        dist_to: dict mapping reachable station numbers to the path distance in meters.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._transfers = {}
        self._nonpref = {}
        self._key = {}
        self._edge_to = {}
        self._run()

    def has_path_to(self, target):
        """Return True if target is reachable from the source."""
        return target in self.dist_to

    def path_with_edges(self, target):
        """Return (station numbers, edges) for the path from source to target.

        stations[0] is the source and stations[-1] is the target.
        edges[i] connects stations[i] to stations[i + 1].
        """
        self._check_reachable(target)
        stations = [target]
        edges = []
        vertex = target
        while vertex != self.source:
            edge = self._edge_to[vertex]
            edges.append(edge)
            vertex = edge.source
            stations.append(vertex)
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes along the path to target."""
        self._check_reachable(target)
        return self._transfers[target]

    def _check_reachable(self, target):
        if target not in self.dist_to:
            raise NoPathError(f"No path exists to station {target}")

    def _make_key(self, dist, transfers, nonpref):
        """Build the priority key for a label according to the query mode.

        Each key is non-decreasing as a path is extended, which keeps Dijkstra correct.
        """
        penalty_m = nonpref * NON_PREFERRED_PENALTY_M
        mode = self.config.mode
        if mode == "shortest_distance":
            return (dist + penalty_m,)
        if mode == "least_transfer":
            return (transfers, dist + penalty_m)
        # comprehensive: composite score in estimated minutes
        return (calculate_estimated_time(dist, transfers) + nonpref * NON_PREFERRED_PENALTY_MIN,)

    def _run(self):
        src = self.source
        self.dist_to[src] = 0
        self._transfers[src] = 0
        self._nonpref[src] = 0
        self._key[src] = self._make_key(0, 0, 0)

        pq = MinPQ()
        pq.insert(self._key[src], src)
        settled = set()
        max_transfers = self.config.max_transfers
        preferred = self.config.preferred_lines

        while not pq.is_empty():
            _, u = pq.del_min()
            if u in settled:
                continue
            settled.add(u)

            incoming = self._edge_to.get(u)
            incoming_line = incoming.line if incoming is not None else None

            for edge in self.graph.adj(u):
                v = edge.dest
                if v in settled:
                    continue

                transfers = self._transfers[u]
                if incoming_line is not None and edge.line != incoming_line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue

                dist = self.dist_to[u] + edge.weight
                nonpref = self._nonpref[u]
                if preferred and edge.line not in preferred:
                    nonpref += 1

                key = self._make_key(dist, transfers, nonpref)
                if v not in self._key or key < self._key[v]:
                    self._key[v] = key
                    self.dist_to[v] = dist
                    self._transfers[v] = transfers
                    self._nonpref[v] = nonpref
                    self._edge_to[v] = edge
                    pq.insert(key, v)
