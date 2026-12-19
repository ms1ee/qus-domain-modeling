"""Shortest path computation with Dijkstra's algorithm over the subway graph.

The search runs over states (station number, arrival line). Keeping the line
of the arriving edge in the state allows the number of line changes (transfers)
to be counted exactly and enforces the maximum transfer limit.

Three query modes are supported (per PRD §2.2):
  * shortest_distance: minimise the number of stations passed; the distance in
                       meters breaks ties. Edges on non-preferred lines are
                       minimised first when line preferences are set.
  * least_transfer:    minimise the number of transfers, then the number of
                       stations passed, then the distance.
  * comprehensive:     minimise a composite score
                       distance + TRANSFER_PENALTY_M * transfers + preference penalties.

Paths are reconstructed by backtracking from the target, so the station list
returned by path_with_edges runs from the target back to the source.
"""

from min_pq import MinPQ

# Composite score penalty for each transfer, roughly equivalent to 5 minutes
# of travel at 1.5 minutes per kilometer.
TRANSFER_PENALTY_M = 3333
# Penalty added per non-preferred edge in the composite score.
NON_PREFERRED_PENALTY_M = 300


class PathNotFoundError(Exception):
    """Raised when no path satisfies the query constraints."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of the MODE_* constants.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    MODE_SHORTEST_DISTANCE = "shortest_distance"
    MODE_LEAST_TRANSFER = "least_transfer"
    MODE_COMPREHENSIVE = "comprehensive"
    VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in self.VALID_MODES:
            raise ValueError(
                f"Unknown mode '{mode}', expected one of {', '.join(self.VALID_MODES)}"
            )
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        if preferred_lines is None:
            preferred = []
        elif isinstance(preferred_lines, str):
            preferred = [preferred_lines]
        else:
            preferred = list(preferred_lines)
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = preferred


class DistanceMap(dict):
    """Mapping station number -> distance; unreachable stations give infinity."""

    def __missing__(self, key):
        return float("inf")


class ShortestPath:
    """Dijkstra-based shortest path search from one source station.

    Attributes:
        source: Source station number.
        config: The PathfindingConfig used for the search.
        dist_to: DistanceMap of station number -> total distance in meters of the
            chosen path (infinity for unreachable stations).
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Unknown source station number: {source}")
        self._graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = DistanceMap()
        self._start = (source, None)
        self._state_keys = {}
        self._state_info = {}
        self._edge_to = {}
        self._best_state = {}
        self._transfers_to = {}
        self._run()

    def _score(self, distance, transfers, nonpreferred, hops):
        """Return the priority key of a partial path for the configured mode."""
        mode = self.config.mode
        if mode == PathfindingConfig.MODE_LEAST_TRANSFER:
            return (transfers, nonpreferred, hops, distance)
        if mode == PathfindingConfig.MODE_COMPREHENSIVE:
            return (
                distance
                + TRANSFER_PENALTY_M * transfers
                + NON_PREFERRED_PENALTY_M * nonpreferred,
            )
        return (nonpreferred, hops, distance, transfers)

    def _run(self):
        """Execute Dijkstra's algorithm over (station, arrival line) states."""
        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        # State info: (distance in meters, transfers, non-preferred edges, stations passed)
        self._state_info[self._start] = (0, 0, 0, 0)
        self._state_keys[self._start] = self._score(0, 0, 0, 0)
        pq = MinPQ()
        pq.insert(self._state_keys[self._start], self._start)
        settled = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            vertex, arrival_line = state
            distance, transfers, nonpreferred, hops = self._state_info[state]

            for edge in self._graph.adj(vertex):
                new_transfers = transfers
                if arrival_line is not None and edge.line != arrival_line:
                    new_transfers += 1
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                new_state = (edge.dest, edge.line)
                if new_state in settled:
                    continue
                new_distance = distance + edge.distance
                is_non_preferred = 1 if preferred and edge.line not in preferred else 0
                new_nonpreferred = nonpreferred + is_non_preferred
                new_hops = hops + 1
                key = self._score(new_distance, new_transfers, new_nonpreferred, new_hops)
                old_key = self._state_keys.get(new_state)
                if old_key is None or key < old_key:
                    self._state_keys[new_state] = key
                    self._state_info[new_state] = (
                        new_distance,
                        new_transfers,
                        new_nonpreferred,
                        new_hops,
                    )
                    self._edge_to[new_state] = (state, edge)
                    pq.insert(key, new_state)

        # Choose the best state for every reached station.
        for state, key in self._state_keys.items():
            vertex = state[0]
            current = self._best_state.get(vertex)
            if current is None or key < self._state_keys[current]:
                self._best_state[vertex] = state
        for vertex, state in self._best_state.items():
            distance, transfers, _, _ = self._state_info[state]
            self.dist_to[vertex] = distance
            self._transfers_to[vertex] = transfers

    def has_path_to(self, target):
        """Return True if the target station is reachable under the constraints."""
        return target in self._best_state

    def _require_reached(self, target):
        if target not in self._best_state:
            raise PathNotFoundError(f"No path found to station number {target}")
        return self._best_state[target]

    def path_with_edges(self, target):
        """Return the path to the target by backtracking from the target.

        Args:
            target: Target station number.

        Returns:
            tuple: (list of station numbers from target back to source,
                    list of Edge objects in the same backtracking order, i.e.
                    edges[i] runs from stations[i + 1] to stations[i]).

        Raises:
            PathNotFoundError: If the target cannot be reached.
        """
        state = self._require_reached(target)
        stations = [state[0]]
        edges = []
        while state != self._start:
            previous, edge = self._edge_to[state]
            edges.append(edge)
            state = previous
            stations.append(state[0])
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to the target.

        Raises:
            PathNotFoundError: If the target cannot be reached.
        """
        self._require_reached(target)
        return self._transfers_to[target]
