"""
Path finding over the subway graph.

Implements Dijkstra's algorithm with a heap-based priority queue (MinPQ),
supporting three query modes, a maximum transfer limit and a line preference.

Search states are (station, arriving line, transfer count). Including the
transfer count in the state guarantees that a path with fewer transfers is
never discarded in favour of a settled path with more transfers, so transfer
counts are minimal for the chosen route.

The line preference is applied as a secondary (tie-breaking) criterion: the
primary cost of each mode is never distorted, so distances reported by
ShortestPath are always true shortest distances. Among equally good paths,
the one using more preferred-line segments is chosen.
"""

import heapq
from itertools import count

from fare_calculator import MINUTES_PER_KM, MINUTES_PER_TRANSFER
from models import Route, Transfer

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)


class NoPathError(Exception):
    """Raised when no path exists under the given constraints."""


class MinPQ:
    """Minimum priority queue implemented on top of a binary heap."""

    def __init__(self):
        self._heap = []
        self._counter = count()  # tie-breaker so items are never compared

    def insert(self, priority, item):
        """Insert an item with the given priority."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self):
        """Remove and return (priority, item) with the smallest priority."""
        priority, _, item = heapq.heappop(self._heap)
        return priority, item

    def is_empty(self):
        return not self._heap

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """Configuration of a path query."""

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode '{mode}', choose from {', '.join(VALID_MODES)}")
        if max_transfers is not None and (not isinstance(max_transfers, int)
                                          or max_transfers < 0):
            raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class ShortestPath:
    """
    Single-source shortest paths (Dijkstra) from a source station.

    Mode cost functions (primary criterion first):
      - shortest_distance: distance (meters), then transfers.
      - least_transfer:    transfers, then distance.
      - comprehensive:     estimated time (1.5 min/km + 5 min/transfer), then transfers.

    In every mode, non-preferred-line segments are used only as a final
    tie-breaker, so the preference never lengthens the chosen path.

    Attributes:
        dist_to: station number -> distance in meters of the chosen path.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Unknown station number: {source}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.algorithm = "Dijkstra (heap-based priority queue)"
        self.dist_to = {}
        self._transfers_to = {}
        self._best_state = {}   # station number -> best settled state
        self._edge_to = {}      # state -> (previous state, edge)
        self._info = {}         # state -> (transfers, distance, non_preferred_segments)
        self._run()

    def _cost(self, transfers, dist, non_preferred):
        """Return the comparable cost tuple for accumulated path values."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (float(transfers), dist, float(non_preferred))
        if mode == MODE_COMPREHENSIVE:
            score = (dist / 1000.0) * MINUTES_PER_KM + transfers * MINUTES_PER_TRANSFER
            return (score, float(non_preferred), float(transfers))
        return (dist, float(transfers), float(non_preferred))

    def _run(self):
        """Execute Dijkstra over (station, arriving line, transfer-count) states."""
        limit = self.config.max_transfers
        preferred = frozenset(self.config.preferred_lines)

        start = (self.source, None, 0)
        self._info[start] = (0, 0.0, 0)
        best = {start: self._cost(0, 0.0, 0)}

        pq = MinPQ()
        pq.insert(best[start], start)
        settled = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)

            node, line, _ = state
            transfers, dist, non_preferred = self._info[state]
            if node not in self._best_state:
                self._best_state[node] = state
                self.dist_to[node] = dist
                self._transfers_to[node] = transfers

            for edge in self.graph.adjacent(node):
                new_transfers = transfers + (1 if line is not None and edge.line != line else 0)
                if limit is not None and new_transfers > limit:
                    continue
                new_non_preferred = non_preferred
                if preferred and edge.line not in preferred:
                    new_non_preferred += 1
                key = (edge.dest, edge.line, new_transfers)
                if key in settled:
                    continue
                info = (new_transfers, dist + edge.distance, new_non_preferred)
                cost = self._cost(*info)
                if key not in best or cost < best[key]:
                    best[key] = cost
                    self._info[key] = info
                    self._edge_to[key] = (state, edge)
                    pq.insert(cost, key)

    def has_path_to(self, target):
        """Return True if the target station is reachable."""
        return target in self._best_state

    def path_with_edges(self, target):
        """
        Return the path to target as (station numbers, edges).

        The station list starts at the source and ends at the target; the edge
        list has one entry fewer and contains the edges used in order.

        Raises NoPathError if the target is unreachable.
        """
        if target not in self._best_state:
            raise NoPathError(f"No path to station number {target}")
        state = self._best_state[target]
        edges = []
        while state in self._edge_to:
            previous, edge = self._edge_to[state]
            edges.append(edge)
            state = previous
        edges.reverse()
        nodes = [self.source] + [edge.dest for edge in edges]
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to target."""
        if target not in self._transfers_to:
            raise NoPathError(f"No path to station number {target}")
        return self._transfers_to[target]


def plan_route(graph, number_to_name, source, target, config=None):
    """
    Compute a complete Route between two station numbers.

    Args:
        graph: the subway Graph.
        number_to_name: mapping from station number to station name.
        source: starting station number.
        target: ending station number.
        config: PathfindingConfig (defaults to shortest distance).

    Returns:
        A Route describing stations, edges, distance, transfers and lines.

    Raises:
        NoPathError if no path satisfies the constraints.
    """
    shortest = ShortestPath(graph, source, config)
    nodes, edges = shortest.path_with_edges(target)
    names = [number_to_name[node] for node in nodes]

    transfers = []
    for i in range(1, len(edges)):
        if edges[i - 1].line != edges[i].line:
            transfers.append(Transfer(
                station_name=names[i],
                from_line=edges[i - 1].line,
                to_line=edges[i].line,
            ))

    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    total = float(sum(edge.distance for edge in edges))
    return Route(
        station_names=names,
        edges=edges,
        total_distance_meters=total,
        transfer_count=shortest.get_transfer_count(target),
        lines_involved=lines,
        transfers=transfers,
    )
