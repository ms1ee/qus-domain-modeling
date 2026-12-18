"""Path calculation over the subway network using Dijkstra's algorithm.

The search runs over states ``(station, line)``: the line is the line used
to arrive at the station (``None`` at the origin). Changing lines at a
station is a transfer; transfers are counted and can be limited.

Supported modes:
    shortest_distance: minimise total distance (ties broken by transfers).
    least_transfer:    minimise transfers (ties broken by distance).
    comprehensive:     minimise a composite score
                       ``distance + transfers * TRANSFER_PENALTY_M``.

A line preference adds ``PREFERENCE_PENALTY_M`` to the score of every
traversed edge that does not belong to a preferred line.

Conventions for unreachable stations (Dijkstra standard):
    dist_to[target] -> float('inf')
    path_with_edges(target) -> ([], [])
    get_transfer_count(target) -> -1
"""

from min_pq import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent extra distance (meters) charged for every transfer in comprehensive mode.
TRANSFER_PENALTY_M = 1500.0
# Extra score (meters) charged for every edge outside the preferred lines.
PREFERENCE_PENALTY_M = 500.0

UNREACHABLE_TRANSFERS = -1


class NoPathError(Exception):
    """Raised when no path exists under the given constraints."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum number of transfers allowed, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown path mode '{mode}'. Valid modes: {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if not isinstance(max_transfers, int) or isinstance(max_transfers, bool):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []


class _DistanceMap(dict):
    """Dictionary returning infinity for stations that were never reached."""

    def __missing__(self, key):
        return float("inf")


class ShortestPath:
    """Dijkstra-based path search from a single source station.

    Attributes:
        source: Station number of the origin.
        config: The PathfindingConfig used for the search.
        dist_to: Mapping station number -> total distance (meters) of the
            selected path from the source; infinity for unreachable stations.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Unknown source station number: {source}")
        self._graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = _DistanceMap()
        # station number -> finalized search state reaching it with the best key
        self._final_state = {}
        # state -> (key, distance, transfers, off_preference_edges, parent_state, edge)
        self._labels = {}
        self._finalized = set()
        self._run()

    def _key(self, dist, transfers, off_pref):
        """Compute the comparable cost key of a label according to the mode."""
        pref_cost = off_pref * PREFERENCE_PENALTY_M
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, dist + pref_cost)
        if mode == MODE_COMPREHENSIVE:
            return (dist + transfers * TRANSFER_PENALTY_M + pref_cost, dist)
        return (dist + pref_cost, transfers)

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line) states."""
        prefs = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        start_state = (self.source, None)
        start_key = self._key(0.0, 0, 0)
        self._labels[start_state] = (start_key, 0.0, 0, 0, None, None)

        pq = MinPQ()
        pq.insert(start_key, start_state)

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in self._finalized:
                continue
            self._finalized.add(state)

            node, line = state
            _, dist, transfers, off_pref, _, _ = self._labels[state]

            # The first finalized state of a station carries its best cost.
            if node not in self._final_state:
                self._final_state[node] = state
                self.dist_to[node] = dist

            for edge in self._graph.adjacent(node):
                next_transfers = transfers
                if line is not None and edge.line != line:
                    # Interchange at this station: switching lines counts as a transfer.
                    next_transfers += 1
                if max_transfers is not None and next_transfers > max_transfers:
                    continue

                next_state = (edge.dest, edge.line)
                if next_state in self._finalized:
                    continue

                next_dist = dist + edge.weight
                next_off = off_pref + (1 if prefs and edge.line not in prefs else 0)
                key = self._key(next_dist, next_transfers, next_off)
                old = self._labels.get(next_state)
                if old is None or key < old[0]:
                    self._labels[next_state] = (
                        key, next_dist, next_transfers, next_off, state, edge,
                    )
                    pq.insert(key, next_state)

    def has_path_to(self, target):
        """Return True if the target station is reachable under the constraints."""
        return target in self._final_state

    def path_with_edges(self, target):
        """Return the path from the source to the target in travel order.

        Returns:
            (stations, edges): ``stations`` lists station numbers from the
            source to the target; ``edges`` lists the traversed edges in the
            same order (edges[i] goes from stations[i] to stations[i + 1]).
            Both lists are empty if the target is unreachable.
        """
        if target not in self._final_state:
            return [], []
        state = self._final_state[target]
        backward_stations = []
        backward_edges = []
        while True:
            _, _, _, _, parent, edge = self._labels[state]
            backward_stations.append(state[0])
            if parent is None:
                break
            backward_edges.append(edge)
            state = parent
        backward_stations.reverse()
        backward_edges.reverse()
        return backward_stations, backward_edges

    def get_transfer_count(self, target):
        """Return the number of line transfers on the path to the target.

        Returns:
            Transfer count, or -1 if the target is unreachable.
        """
        if target not in self._final_state:
            return UNREACHABLE_TRANSFERS
        state = self._final_state[target]
        return self._labels[state][2]
