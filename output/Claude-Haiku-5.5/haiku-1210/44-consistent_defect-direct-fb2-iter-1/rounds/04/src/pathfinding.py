"""Path calculation on the subway network.

The shortest path is computed with Dijkstra's algorithm on a state graph whose
states are (station number, line used to arrive). Using the arrival line as
part of the state makes transfers explicit: a transfer is counted whenever the
next edge belongs to a different line than the previous one. The priority
queue is the heap-based MinPQ, giving O((V+E) log V) behaviour.

Supported query modes:
    * shortest_distance : minimise the total distance in meters.
    * least_transfer    : minimise the number of transfers, then distance.
    * comprehensive     : minimise a composite score
                          distance + transfers * TRANSFER_PENALTY_M
                          (5 minutes of travel time expressed in meters at
                          1.5 minutes per km).

Optional constraints:
    * max_transfers     : routes requiring more transfers are discarded.
    * preferred_lines   : edges outside these lines are penalised, so the
                          preferred lines are used whenever reasonable.
"""

import math
from dataclasses import dataclass, field
from typing import List, Optional

from min_pq import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
SUPPORTED_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# 5 minutes of transfer time expressed in meters (5 min / 1.5 min per km).
TRANSFER_PENALTY_M = 3333
# Penalty counted for each edge that is not on a preferred line.
PREFERENCE_PENALTY = 1


class PathNotFoundError(ValueError):
    """Raised when no route satisfies the query constraints."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of SUPPORTED_MODES.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []

    def validate(self):
        """Validate the configuration. Returns self.

        Raises:
            ValueError: If the mode or the transfer limit is invalid.
        """
        if self.mode not in SUPPORTED_MODES:
            raise ValueError(
                f"Unsupported mode '{self.mode}', choose from {', '.join(SUPPORTED_MODES)}"
            )
        if self.max_transfers is not None:
            if isinstance(self.max_transfers, bool) or not isinstance(self.max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if self.max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        return self


class ShortestPath:
    """Single-source shortest paths with Dijkstra's algorithm.

    Attributes:
        dist_to: dict station number -> distance (meters) of the chosen route.
            Unreachable stations have distance math.inf.
        transfers_to: dict station number -> number of transfers of the chosen
            route (0 for unreachable stations).
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.config.validate()
        self.dist_to = {}
        self.transfers_to = {}
        self._totals = {}  # state -> (preference violations, transfers, distance)
        self._parent = {}  # state -> (previous state, Edge)
        self._best_state = {}  # station number -> best state reaching it
        self._run()

    # --------------------------------------------------------------- helpers
    def _key(self, totals):
        """Map accumulated totals to the comparable cost of the active mode."""
        violations, transfers, distance = totals
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (violations, transfers, distance)
        if mode == MODE_COMPREHENSIVE:
            return (violations, distance + transfers * TRANSFER_PENALTY_M, distance)
        return (violations, distance, transfers)

    # ------------------------------------------------------------- algorithm
    def _run(self):
        """Execute Dijkstra's algorithm on the (station, arrival line) states."""
        start = (self.source, None)
        self._totals[start] = (0, 0, 0)
        queue = MinPQ()
        queue.insert(self._key((0, 0, 0)), start)

        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers
        settled = set()
        settled_order = []

        while not queue.is_empty():
            _, state = queue.del_min()
            if state in settled:
                continue
            settled.add(state)
            settled_order.append(state)

            vertex, last_line = state
            violations, transfers, distance = self._totals[state]

            for edge in self.graph.adjacent(vertex):
                transfer = 1 if (last_line is not None and edge.line != last_line) else 0
                new_transfers = transfers + transfer
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                new_violations = violations
                if preferred and edge.line not in preferred:
                    new_violations += PREFERENCE_PENALTY
                new_totals = (new_violations, new_transfers, distance + edge.weight)
                new_state = (edge.dest, edge.line)
                if new_state in settled:
                    continue
                new_key = self._key(new_totals)
                old_totals = self._totals.get(new_state)
                if old_totals is not None and self._key(old_totals) <= new_key:
                    continue
                self._totals[new_state] = new_totals
                self._parent[new_state] = (state, edge)
                queue.insert(new_key, new_state)

        # Pick the best arrival state for every reached station.
        for state in settled_order:
            station = state[0]
            current = self._best_state.get(station)
            if current is None or self._key(self._totals[state]) < self._key(self._totals[current]):
                self._best_state[station] = state
        # The source is always reached at zero cost.
        self._best_state[self.source] = start

        for station, state in self._best_state.items():
            _, transfers, distance = self._totals[state]
            self.dist_to[station] = distance
            self.transfers_to[station] = transfers

        # Unreachable stations: infinite distance, no transfers.
        for vertex in self.graph.vertices():
            self.dist_to.setdefault(vertex, math.inf)
            self.transfers_to.setdefault(vertex, 0)

    # ----------------------------------------------------------------- query
    def has_path_to(self, target):
        """Return True if the target station is reachable under the constraints."""
        return target in self._best_state

    def distance_to(self, target):
        """Return the distance (meters) of the route to target, math.inf if unreachable."""
        return self.dist_to.get(target, math.inf)

    def path_with_edges(self, target):
        """Return the route to ``target`` generated by backtracking.

        The sequences are ordered from the target back to the source (end to start),
        as produced by backtracking through the predecessor links.

        Returns:
            tuple: (list of station numbers from target to source,
                    list of Edge objects in the same backtracking order).
            If the target is unreachable, returns ([], []).
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []
        stations = []
        edges = []
        current = state
        while True:
            stations.append(current[0])
            parent = self._parent.get(current)
            if parent is None:
                break
            previous, edge = parent
            edges.append(edge)
            current = previous
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of transfers of the route to ``target`` (0 if unknown)."""
        return self.transfers_to.get(target, 0)


@dataclass
class RouteResult:
    """Complete description of a computed route.

    Attributes:
        start / end: Canonical station names.
        mode: Query mode used.
        max_transfers: Transfer limit used (None = unlimited).
        preferred_lines: Preferred lines used.
        stations: Station names in travel order (start -> end).
        station_numbers: Station numbers in travel order.
        edges: Edges in travel order.
        distance_m: Total distance in meters.
        transfer_count: Number of transfers.
        lines: Ordered unique line names used.
        transfers: List of dicts {station, from_line, to_line}.
    """

    start: str
    end: str
    mode: str
    max_transfers: Optional[int]
    preferred_lines: List[str] = field(default_factory=list)
    stations: List[str] = field(default_factory=list)
    station_numbers: List[int] = field(default_factory=list)
    edges: list = field(default_factory=list)
    distance_m: int = 0
    transfer_count: int = 0
    lines: List[str] = field(default_factory=list)
    transfers: List[dict] = field(default_factory=list)


def find_route(network, start_name, end_name, config=None):
    """Compute the route between two stations of a SubwayNetwork.

    Args:
        network: A network.SubwayNetwork instance.
        start_name: Canonical starting station name.
        end_name: Canonical ending station name.
        config: PathfindingConfig (defaults to shortest distance).

    Returns:
        RouteResult

    Raises:
        StationNotFoundError: If a station is unknown.
        ValueError: If start and end are the same or the config is invalid.
        PathNotFoundError: If no route satisfies the constraints.
    """
    config = config if config is not None else PathfindingConfig()
    config.validate()
    src = network.number_of(start_name)
    dst = network.number_of(end_name)
    if src == dst:
        raise ValueError("Starting station cannot be the same as the ending station")

    sp = ShortestPath(network.graph, src, config)
    if not sp.has_path_to(dst):
        constraint = ""
        if config.max_transfers is not None:
            constraint = f" within {config.max_transfers} transfer(s)"
        raise PathNotFoundError(
            f"No route found from '{start_name}' to '{end_name}'{constraint}"
        )

    # Backtracked sequences run end -> start; convert to travel order.
    backtracked_numbers, backtracked_edges = sp.path_with_edges(dst)
    numbers = list(reversed(backtracked_numbers))
    edges = list(reversed(backtracked_edges))
    names = [network.name_of(number) for number in numbers]
    distance = sum(edge.weight for edge in edges)

    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    transfers = []
    for index in range(1, len(edges)):
        if edges[index - 1].line != edges[index].line:
            transfers.append(
                {
                    "station": names[index],
                    "from_line": edges[index - 1].line,
                    "to_line": edges[index].line,
                }
            )

    return RouteResult(
        start=start_name,
        end=end_name,
        mode=config.mode,
        max_transfers=config.max_transfers,
        preferred_lines=list(config.preferred_lines),
        stations=names,
        station_numbers=numbers,
        edges=edges,
        distance_m=distance,
        transfer_count=len(transfers),
        lines=lines,
        transfers=transfers,
    )


def shortest_distance_path(network, start_name, end_name, max_transfers=None, preferred_lines=None):
    """Query the route with the minimum total distance."""
    config = PathfindingConfig(MODE_SHORTEST_DISTANCE, max_transfers, preferred_lines)
    return find_route(network, start_name, end_name, config)


def least_transfer_path(network, start_name, end_name, max_transfers=None, preferred_lines=None):
    """Query the route with the minimum number of transfers."""
    config = PathfindingConfig(MODE_LEAST_TRANSFER, max_transfers, preferred_lines)
    return find_route(network, start_name, end_name, config)


def comprehensive_path(network, start_name, end_name, max_transfers=None, preferred_lines=None):
    """Query the route balancing distance and transfers."""
    config = PathfindingConfig(MODE_COMPREHENSIVE, max_transfers, preferred_lines)
    return find_route(network, start_name, end_name, config)
