"""Shortest-path computation over the subway graph using Dijkstra's algorithm.

The search runs over states ``(station, line, transfers)`` so that the
number of transfers can be tracked and limited exactly. Costs are measured
in meters, with optional penalties for transfers and non-preferred lines.
"""

from min_pq import MinPQ
from models import Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

DEFAULT_MAX_TRANSFERS = 6

# Penalty (in meter-equivalents) added for each transfer.
TRANSFER_PENALTY_COMPREHENSIVE = 500.0
# Very large penalty so that transfers dominate distance in least_transfer mode.
TRANSFER_PENALTY_LEAST_TRANSFER = 1e9
# Penalty added for each edge that is not on a preferred line.
LINE_PREFERENCE_PENALTY = 100.0


class PathfindingError(Exception):
    """Base class for path computation errors."""


class NoPathError(PathfindingError):
    """Raised when no path satisfies the query constraints."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of :data:`VALID_MODES`.
        max_transfers: Maximum number of transfers allowed (non-negative int).
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_COMPREHENSIVE, max_transfers=DEFAULT_MAX_TRANSFERS,
                 preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(
                f"unsupported mode '{mode}', choose from {', '.join(VALID_MODES)}"
            )
        if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
            raise ValueError("max_transfers must be an integer")
        if max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])

    def __repr__(self) -> str:
        return (f"PathfindingConfig(mode={self.mode!r}, "
                f"max_transfers={self.max_transfers!r}, "
                f"preferred_lines={self.preferred_lines!r})")


class ShortestPath:
    """Dijkstra-based shortest path computation from a single source.

    Attributes:
        dist_to: dict mapping station number -> best accumulated cost.
            The cost is in meters, plus any mode/preference penalties.
    """

    def __init__(self, graph: Graph, source, config=None):
        if not graph.has_node(source):
            raise ValueError(f"source station number {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._best_state = {}   # node -> state reaching it with minimal cost
        self._parent = {}       # state -> (previous_state, edge) or None
        self._run()

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------
    def _step_cost(self, edge, prev_line):
        """Return ``(cost, transfer_flag)`` for traversing ``edge``.

        A transfer is counted when the line changes after the first edge.
        """
        transfer = 1 if (prev_line is not None and edge.line != prev_line) else 0
        cost = edge.weight
        if self.config.mode == MODE_LEAST_TRANSFER:
            cost += transfer * TRANSFER_PENALTY_LEAST_TRANSFER
        elif self.config.mode == MODE_COMPREHENSIVE:
            cost += transfer * TRANSFER_PENALTY_COMPREHENSIVE
        if self.config.preferred_lines and edge.line not in self.config.preferred_lines:
            cost += LINE_PREFERENCE_PENALTY
        return cost, transfer

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over (node, line, transfers) states."""
        limit = self.config.max_transfers
        start = (self.source, None, 0)
        best = {start: 0.0}
        self._parent = {start: None}
        settled = set()
        pq = MinPQ()
        pq.insert(start, 0.0)

        while not pq.is_empty():
            state, cost = pq.del_min()
            settled.add(state)
            node, line, transfers = state

            if node not in self.dist_to:
                self.dist_to[node] = cost
                self._best_state[node] = state

            for edge in self.graph.adjacent(node):
                nxt = edge.other(node)
                step_cost, step_transfer = self._step_cost(edge, line)
                new_transfers = transfers + step_transfer
                if limit is not None and new_transfers > limit:
                    continue
                nstate = (nxt, edge.line, new_transfers)
                if nstate in settled:
                    continue
                ncost = cost + step_cost
                old = best.get(nstate)
                if old is None or ncost < old:
                    best[nstate] = ncost
                    self._parent[nstate] = (state, edge)
                    if pq.contains(nstate):
                        pq.decrease_key(nstate, ncost)
                    else:
                        pq.insert(nstate, ncost)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def has_path(self, target) -> bool:
        """Return True if ``target`` is reachable under the constraints."""
        return target in self.dist_to

    def path_with_edges(self, target):
        """Return the station numbers and edges of the path to ``target``.

        Returns:
            ``(nodes, edges)`` where ``nodes`` runs from the source to the
            target and ``edges`` has one fewer element than ``nodes``.

        Raises:
            NoPathError: If the target is unreachable.
        """
        if target not in self.dist_to:
            raise NoPathError(f"no path to station number {target}")
        state = self._best_state[target]
        nodes = []
        edges = []
        while True:
            nodes.append(state[0])
            parent = self._parent.get(state)
            if parent is None:
                break
            prev_state, edge = parent
            edges.append(edge)
            state = prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target) -> int:
        """Return the number of line changes along the path to ``target``."""
        _, edges = self.path_with_edges(target)
        count = 0
        for previous, current in zip(edges, edges[1:]):
            if previous.line != current.line:
                count += 1
        return count

    def get_path_distance(self, target) -> float:
        """Return the total physical distance in meters along the path."""
        _, edges = self.path_with_edges(target)
        return sum(edge.distance for edge in edges)
