"""Path calculation: Dijkstra's shortest path over the subway state graph.

Each Dijkstra state is a pair (station number, line of the last edge used).
This lets the algorithm account for line changes (transfers) exactly. The
network is traversed as an undirected graph (connections usable both ways).

Path modes:
    shortest_distance - minimize total distance in meters.
    least_transfer    - minimize the number of transfers (distance breaks ties).
    comprehensive     - minimize distance plus a penalty per transfer.

Line preference: edges not on the preferred lines receive a small penalty,
and max_transfers prunes any path that would exceed the transfer limit.
"""

from dataclasses import dataclass

from min_pq import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance (meters) added for each transfer in comprehensive mode.
TRANSFER_PENALTY_METERS = 1000.0
# Cost of a transfer in least_transfer mode; large enough to dominate distance.
LEAST_TRANSFER_WEIGHT = 1e9
# Extra cost (meters) for travelling on a line that is not preferred.
PREFERENCE_PENALTY_METERS = 500.0


class PathNotFoundError(Exception):
    """Raised when no path satisfying the constraints exists."""


class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: one of MODES.
        max_transfers: maximum allowed number of transfers, or None for no limit.
        preferred_lines: list of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in MODES:
            raise ValueError(f"Unknown path mode: {mode!r}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []

    def transfer_cost(self):
        """Cost added to the Dijkstra score for each line change."""
        if self.mode == MODE_LEAST_TRANSFER:
            return LEAST_TRANSFER_WEIGHT
        if self.mode == MODE_COMPREHENSIVE:
            return TRANSFER_PENALTY_METERS
        return 0.0


class ShortestPath:
    """Dijkstra's algorithm from a single source station.

    Attributes:
        dist_to: dict mapping station number -> travelled distance in meters
                 for the best path found to that station.
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._transfers = {}
        self._final_state = {}
        self._best = {}
        self._state_distance = {}
        self._state_transfers = {}
        self._prev = {}
        self._compute()

    def _compute(self):
        cfg = self.config
        start = (self.source, None)
        self._best[start] = 0.0
        self._state_distance[start] = 0
        self._state_transfers[start] = 0
        self._prev[start] = None

        pq = MinPQ()
        pq.insert(0.0, start)
        transfer_cost = cfg.transfer_cost()

        while not pq.is_empty():
            score, state = pq.del_min()
            if score > self._best[state]:
                continue  # stale queue entry
            node, line = state

            # The first time a station is settled is its optimal state.
            if node not in self.dist_to:
                self.dist_to[node] = self._state_distance[state]
                self._transfers[node] = self._state_transfers[state]
                self._final_state[node] = state

            for edge in self.graph.neighbors(node):
                transfers = self._state_transfers[state]
                cost = edge.weight
                if line is not None and edge.line != line:
                    transfers += 1
                    cost += transfer_cost
                if cfg.max_transfers is not None and transfers > cfg.max_transfers:
                    continue
                if cfg.preferred_lines and edge.line not in cfg.preferred_lines:
                    cost += PREFERENCE_PENALTY_METERS

                new_score = score + cost
                new_state = (edge.dest, edge.line)
                if new_state not in self._best or new_score < self._best[new_state]:
                    self._best[new_state] = new_score
                    self._state_distance[new_state] = self._state_distance[state] + edge.distance
                    self._state_transfers[new_state] = transfers
                    self._prev[new_state] = (state, edge)
                    pq.insert(new_score, new_state)

    def has_path_to(self, target):
        """Return True if target is reachable from the source."""
        return target in self._final_state

    def path_with_edges(self, target):
        """Return (station numbers, edges) for the path from source to target.

        Stations are listed from source to target; the edge list has one
        fewer element. Returns ([], []) if target is unreachable.
        """
        if target not in self._final_state:
            return [], []
        state = self._final_state[target]
        edges = []
        prev = self._prev[state]
        while prev is not None:
            prev_state, edge = prev
            edges.append(edge)
            prev = self._prev[prev_state]
        edges.reverse()
        numbers = [self.source] + [e.dest for e in edges]
        return numbers, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to target."""
        if target not in self._transfers:
            raise PathNotFoundError(f"Station {target!r} is unreachable from {self.source!r}")
        return self._transfers[target]


@dataclass
class Route:
    """A computed journey.

    Attributes:
        station_numbers: station numbers from start to end.
        station_names: station names from start to end.
        edges: edges travelled, in order.
        distance: total distance in meters.
        transfers: number of line changes.
        lines: ordered list of distinct lines used.
        transfer_points: list of dicts describing each transfer station.
    """

    station_numbers: list
    station_names: list
    edges: list
    distance: int
    transfers: int
    lines: list
    transfer_points: list


def find_route(graph, names, source, target, config=None):
    """Compute the route between two station numbers.

    names is a list mapping station number -> station name.
    Raises PathNotFoundError if no route satisfies the constraints.
    """
    config = config if config is not None else PathfindingConfig()
    sp = ShortestPath(graph, source, config)
    if not sp.has_path_to(target):
        raise PathNotFoundError(
            f"no route between '{names[source]}' and '{names[target]}'"
            + (f" with at most {config.max_transfers} transfer(s)"
               if config.max_transfers is not None else "")
        )

    numbers, edges = sp.path_with_edges(target)
    distance = sum(e.distance for e in edges)

    transfers = 0
    lines = []
    transfer_points = []
    for i, edge in enumerate(edges):
        if edge.line not in lines:
            lines.append(edge.line)
        if i > 0 and edges[i - 1].line != edge.line:
            transfers += 1
            station_no = numbers[i]
            station_name = names[station_no]
            all_lines = graph.lines_of(station_name)
            for ln in (edges[i - 1].line, edge.line):
                if ln not in all_lines:
                    all_lines.append(ln)
            transfer_points.append({
                "station": station_name,
                "from_line": edges[i - 1].line,
                "to_line": edge.line,
                "lines": all_lines,
            })

    return Route(
        station_numbers=numbers,
        station_names=[names[n] for n in numbers],
        edges=edges,
        distance=distance,
        transfers=transfers,
        lines=lines,
        transfer_points=transfer_points,
    )


def _mode_route(graph, names, source, target, mode, max_transfers, preferred_lines):
    config = PathfindingConfig(mode, max_transfers, preferred_lines)
    return find_route(graph, names, source, target, config)


def shortest_distance_path(graph, names, source, target, max_transfers=None, preferred_lines=None):
    """Route minimizing total distance."""
    return _mode_route(graph, names, source, target, MODE_SHORTEST_DISTANCE,
                       max_transfers, preferred_lines)


def minimum_transfer_path(graph, names, source, target, max_transfers=None, preferred_lines=None):
    """Route minimizing the number of transfers."""
    return _mode_route(graph, names, source, target, MODE_LEAST_TRANSFER,
                       max_transfers, preferred_lines)


def comprehensive_optimal_path(graph, names, source, target, max_transfers=None, preferred_lines=None):
    """Route balancing distance and transfers with a composite score."""
    return _mode_route(graph, names, source, target, MODE_COMPREHENSIVE,
                       max_transfers, preferred_lines)
