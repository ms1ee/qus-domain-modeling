"""Path search over the subway graph using Dijkstra's algorithm.

The search runs over states (station, line_of_last_edge). This allows the
number of transfers (line changes) to be tracked exactly, so that minimum
transfer routes, transfer limits and composite scoring can all be computed
with the same priority-queue based Dijkstra implementation.

Supported modes:
    shortest_distance : minimise total distance (meters).
    least_transfer    : minimise transfers, ties broken by distance.
    comprehensive     : minimise distance + TRANSFER_PENALTY_METERS * transfers.

A line preference adds LINE_PREFERENCE_PENALTY_METERS to the search cost of
every connection that is not on a preferred line. The penalty only influences
route choice; reported distances are always the real distances.
"""

from min_pq import MinPQ
from models import Graph

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")

# Composite-score equivalent of one transfer (about 5 minutes at 1.5 min/km).
TRANSFER_PENALTY_METERS = 3000
# Soft penalty applied to connections outside the preferred lines.
LINE_PREFERENCE_PENALTY_METERS = 1500


class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum allowed number of transfers, or None for no limit.
        preferred_lines: list of preferred line names (empty for no preference).
    """

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(
                f"unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}"
            )
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers cannot be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []


class ShortestPath:
    """Dijkstra-based shortest path computation from a single source station.

    Args:
        graph: the Graph to search.
        source: station number of the starting station.
        config: PathfindingConfig (defaults to shortest-distance mode).

    Attributes:
        dist_to: dict mapping station number -> actual distance in meters of the
            best path found to that station.
    """

    def __init__(self, graph, source, config=None):
        if not isinstance(graph, Graph):
            raise TypeError("graph must be a Graph instance")
        if not graph.has_vertex(source):
            raise ValueError(f"unknown source station number: {source}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        # station number -> best state (station, line) reached for that station
        self._best_state = {}
        # state -> (cost tuple, distance, transfers, preference penalty)
        self._state_info = {}
        # state -> (previous state, edge used to reach it)
        self._edge_to = {}
        self._start_state = (source, None)
        self._run()

    def _cost(self, distance, transfers, penalty):
        """Return the comparable search cost of a partial path."""
        mode = self.config.mode
        if mode == "least_transfer":
            return (transfers, distance + penalty)
        if mode == "comprehensive":
            return (distance + penalty + TRANSFER_PENALTY_METERS * transfers,)
        return (distance + penalty,)

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line) states."""
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)
        start = self._start_state
        start_cost = self._cost(0, 0, 0)
        self._state_info[start] = (start_cost, 0, 0, 0)

        pq = MinPQ()
        pq.insert(start_cost, start)
        done = set()

        while not pq.is_empty():
            state = pq.del_min()
            if state in done:
                continue
            done.add(state)

            _, distance, transfers, penalty = self._state_info[state]
            node, line = state

            # The first time a station is settled gives its optimal path.
            if node not in self._best_state:
                self._best_state[node] = state
                self.dist_to[node] = distance

            for edge in self.graph.adjacent(node):
                nxt = edge.other(node)
                new_transfers = transfers
                if line is not None and line != edge.line:
                    new_transfers += 1
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                key = (nxt, edge.line)
                if key in done:
                    continue
                new_distance = distance + edge.weight
                new_penalty = penalty
                if preferred and edge.line not in preferred:
                    new_penalty += LINE_PREFERENCE_PENALTY_METERS
                new_cost = self._cost(new_distance, new_transfers, new_penalty)
                old = self._state_info.get(key)
                if old is None or new_cost < old[0]:
                    self._state_info[key] = (new_cost, new_distance, new_transfers, new_penalty)
                    self._edge_to[key] = (state, edge)
                    pq.insert(new_cost, key)

    def has_path_to(self, target):
        """Return True if `target` is reachable from the source."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Reconstruct the path from the source to `target`.

        Returns:
            (list of station numbers in order, list of Edge objects in order).
            Both lists are empty if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        nodes = [state[0]]
        edges = []
        while state != self._start_state:
            prev, edge = self._edge_to[state]
            edges.append(edge)
            nodes.append(prev[0])
            state = prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to `target`.

        Returns 0 if the target is unreachable or equal to the source.
        """
        _, edges = self.path_with_edges(target)
        count = 0
        for i in range(1, len(edges)):
            if edges[i - 1].line != edges[i].line:
                count += 1
        return count
