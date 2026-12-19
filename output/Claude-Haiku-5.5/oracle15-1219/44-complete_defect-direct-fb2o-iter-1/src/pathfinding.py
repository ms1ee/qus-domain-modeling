"""
Shortest path computation on the subway graph.

The search is Dijkstra's algorithm over labelled states ``(station, line)``
so that line changes (transfers) can be counted, limited and penalised. The
priority queue is a binary heap (``MinPQ``), giving O((V + E) log V) behaviour.

Supported modes:
    shortest_distance : minimise total travelled distance.
    least_transfer    : minimise number of transfers first, then distance.
    comprehensive     : distance plus a penalty per transfer.

A ``line_preference`` adds a penalty to edges on lines other than the
preferred ones; reported distances are always the true physical distances.
"""

from min_pq import MinPQ


MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

TRANSFER_PENALTY_M = 500.0          # comprehensive mode: cost per transfer (meters-equivalent)
LEAST_TRANSFER_WEIGHT = 1e9         # least_transfer mode: lexicographic weight of a transfer
PREFERRED_LINE_PENALTY_M = 300.0    # cost added for each edge not on a preferred line


class PathNotFoundError(Exception):
    """Raised when no route exists between two stations under the current settings."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of ``VALID_MODES``.
        max_transfers: maximum allowed transfers, or None for no limit.
        preferred_lines: list of line names that are preferred.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])

    def validate(self):
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in VALID_MODES:
            raise ValueError(f"Unknown path mode '{self.mode}'")
        if self.max_transfers is not None:
            if not isinstance(self.max_transfers, int) or isinstance(self.max_transfers, bool):
                raise ValueError("max_transfers must be an integer")
            if self.max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        if not all(isinstance(x, str) for x in self.preferred_lines):
            raise ValueError("preferred_lines must be a list of strings")


class _Label:
    """A labelled search state reached at a station via a given line."""

    __slots__ = ("node", "line", "cost", "distance", "transfers", "parent", "edge")

    def __init__(self, node, line, cost, distance, transfers, parent, edge):
        self.node = node
        self.line = line
        self.cost = cost
        self.distance = distance
        self.transfers = transfers
        self.parent = parent
        self.edge = edge


class ShortestPath:
    """Single-source shortest path computation.

    After construction the following are available:
        dist_to: dict station number -> physical distance (meters) of the best route.
        transfers_to: dict station number -> number of transfers of the best route.

    Args:
        graph: a ``models.Graph`` instance.
        source: station number of the starting station.
        config: optional ``PathfindingConfig``; defaults to shortest distance.
    """

    def __init__(self, graph, source, config=None):
        if source not in graph.adj:
            raise ValueError(f"Unknown source station number: {source}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.config.validate()

        self.dist_to = {}
        self.transfers_to = {}
        self._best = {}
        self._limit = self.config.max_transfers
        self._run()

    # ------------------------------------------------------------------ helpers

    def _state_key(self, node, line, transfers):
        """Return the search-state key. Transfers are part of the key only when limited."""
        if self._limit is None:
            return (node, line)
        return (node, line, transfers)

    def _step_cost(self, edge, transfer):
        """Compute the search cost of traversing ``edge``."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            base = (LEAST_TRANSFER_WEIGHT if transfer else 0.0) + edge.weight
        elif mode == MODE_COMPREHENSIVE:
            base = edge.weight + (TRANSFER_PENALTY_M if transfer else 0.0)
        else:
            base = float(edge.weight)

        penalty = 0.0
        preferred = self.config.preferred_lines
        if preferred and edge.line not in preferred:
            penalty = PREFERRED_LINE_PENALTY_M
        return base + penalty

    # --------------------------------------------------------------- algorithm

    def _run(self):
        """Run Dijkstra's algorithm over labelled states."""
        pq = MinPQ()
        labels = {}
        settled = set()

        start = _Label(self.source, None, 0.0, 0, 0, None, None)
        start_key = self._state_key(self.source, None, 0)
        labels[start_key] = start
        pq.insert(0.0, start_key)

        while not pq.is_empty():
            _, key = pq.del_min()
            if key in settled:
                continue
            settled.add(key)
            label = labels[key]
            node = label.node

            if node not in self._best:
                self._best[node] = label
                self.dist_to[node] = label.distance
                self.transfers_to[node] = label.transfers

            for edge in self.graph.neighbors(node):
                transfer = 1 if (label.line is not None and edge.line != label.line) else 0
                new_transfers = label.transfers + transfer
                if self._limit is not None and new_transfers > self._limit:
                    continue

                new_key = self._state_key(edge.dest, edge.line, new_transfers)
                if new_key in settled:
                    continue

                new_cost = label.cost + self._step_cost(edge, transfer)
                old = labels.get(new_key)
                if old is None or new_cost < old.cost:
                    labels[new_key] = _Label(
                        edge.dest, edge.line, new_cost,
                        label.distance + edge.weight, new_transfers, label, edge,
                    )
                    pq.insert(new_cost, new_key)

    # ------------------------------------------------------------- public API

    def has_path_to(self, target):
        """Return True if station number ``target`` is reachable."""
        return target in self._best

    def path_with_edges(self, target):
        """Return the route to ``target`` as station numbers and traversed edges.

        Returns:
            tuple: ``(nodes, edges)`` where ``nodes`` starts with the source and
            ends with ``target``, and ``edges[i]`` connects ``nodes[i]`` to
            ``nodes[i + 1]``.

        Raises:
            PathNotFoundError: if the target is unreachable.
        """
        if target not in self._best:
            raise PathNotFoundError(f"No path to station number {target}")

        nodes = []
        edges = []
        label = self._best[target]
        while label is not None:
            nodes.append(label.node)
            if label.edge is not None:
                edges.append(label.edge)
            label = label.parent
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the route to ``target``.

        Raises:
            PathNotFoundError: if the target is unreachable.
        """
        if target not in self.transfers_to:
            raise PathNotFoundError(f"No path to station number {target}")
        return self.transfers_to[target]
