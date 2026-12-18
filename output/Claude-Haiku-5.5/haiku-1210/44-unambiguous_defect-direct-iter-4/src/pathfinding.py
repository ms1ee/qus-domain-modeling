"""Shortest path computation on the subway graph.

The search is Dijkstra's algorithm driven by the priority queue in ``min_pq``.
Because a transfer depends on the line that was used to reach a station, the
search state is the pair (station, arriving line). Each mode defines its own
cost key:

* ``shortest_distance``: minimise total distance (meters).
* ``least_transfer``: minimise (transfer count, distance) lexicographically.
* ``comprehensive``: minimise distance plus a penalty per transfer.

Soft line preferences add a penalty to edges that do not belong to the
preferred lines.
"""

from min_pq import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Penalty (in equivalent meters) applied per transfer in comprehensive mode.
TRANSFER_PENALTY_M = 800
# Penalty (in equivalent meters) for edges outside the preferred lines.
PREFERENCE_PENALTY_M = 500


class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum allowed transfers, or None for no limit.
        preferred_lines: list of preferred line names (may be empty).
    """

    def __init__(self):
        self.mode = MODE_SHORTEST_DISTANCE
        self.max_transfers = None
        self.preferred_lines = []

    def validate(self):
        """Raise ValueError when the configuration is inconsistent."""
        if self.mode not in VALID_MODES:
            raise ValueError(f"unsupported mode '{self.mode}'")
        if self.max_transfers is not None:
            if isinstance(self.max_transfers, bool) or not isinstance(self.max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if self.max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        if not isinstance(self.preferred_lines, list):
            self.preferred_lines = list(self.preferred_lines or [])


class _SearchState:
    """A labelled search state: station reached while riding ``line``."""

    __slots__ = ("node", "line", "key", "cost", "distance", "transfers", "prev", "edge")

    def __init__(self, node, line, key, cost, distance, transfers, prev, edge):
        self.node = node
        self.line = line
        self.key = key
        self.cost = cost
        self.distance = distance
        self.transfers = transfers
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Single-source shortest paths over a subway :class:`models.Graph`.

    Attributes:
        dist_to: dict mapping station number -> actual distance (meters) of the
            chosen path from the source.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_node(source):
            raise ValueError(f"unknown source station number: {source}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.config.validate()
        self.dist_to = {}
        self._settled = {}
        self._run()

    # ----- cost model -----------------------------------------------------
    def _make_key(self, cost, transfers):
        if self.config.mode == MODE_LEAST_TRANSFER:
            return (transfers, cost)
        return (cost,)

    def _edge_preference_penalty(self, edge):
        preferred = self.config.preferred_lines
        if preferred and edge.line not in preferred:
            return PREFERENCE_PENALTY_M
        return 0

    # ----- Dijkstra -------------------------------------------------------
    def _run(self):
        mode = self.config.mode
        max_transfers = self.config.max_transfers

        start = _SearchState(
            node=self.source,
            line=None,
            key=self._make_key(0, 0),
            cost=0,
            distance=0,
            transfers=0,
            prev=None,
            edge=None,
        )
        best = {(self.source, None): start}
        queue = MinPQ()
        queue.insert(start.key, start)
        settled = set()

        while not queue.is_empty():
            _, state = queue.del_min()
            state_key = (state.node, state.line)
            if state_key in settled:
                continue
            settled.add(state_key)

            # States are settled in increasing key order, so the first settled
            # state of a station is its best one.
            if state.node not in self._settled:
                self._settled[state.node] = state
                self.dist_to[state.node] = state.distance

            for edge in self.graph.adj(state.node):
                neighbour = edge.other(state.node)
                next_key = (neighbour, edge.line)
                if next_key in settled:
                    continue

                is_transfer = state.line is not None and edge.line != state.line
                transfers = state.transfers + (1 if is_transfer else 0)
                if max_transfers is not None and transfers > max_transfers:
                    continue

                cost = state.cost + edge.weight + self._edge_preference_penalty(edge)
                if mode == MODE_COMPREHENSIVE and is_transfer:
                    cost += TRANSFER_PENALTY_M

                candidate = _SearchState(
                    node=neighbour,
                    line=edge.line,
                    key=self._make_key(cost, transfers),
                    cost=cost,
                    distance=state.distance + edge.weight,
                    transfers=transfers,
                    prev=state,
                    edge=edge,
                )
                previous = best.get(next_key)
                if previous is None or candidate.key < previous.key:
                    best[next_key] = candidate
                    queue.insert(candidate.key, candidate)

    # ----- queries --------------------------------------------------------
    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the configuration."""
        return target in self._settled

    def distance_to(self, target):
        """Return the distance (meters) to ``target`` or None if unreachable."""
        return self.dist_to.get(target)

    def path_with_edges(self, target):
        """Return (station numbers, edges) from the source to ``target``.

        Returns ([], []) when the target is unreachable.
        """
        state = self._settled.get(target)
        if state is None:
            return [], []
        stations = []
        edges = []
        current = state
        while current is not None:
            stations.append(current.node)
            if current.edge is not None:
                edges.append(current.edge)
            current = current.prev
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Number of line transfers on the path to ``target`` (0 if unreachable)."""
        state = self._settled.get(target)
        return state.transfers if state is not None else 0
