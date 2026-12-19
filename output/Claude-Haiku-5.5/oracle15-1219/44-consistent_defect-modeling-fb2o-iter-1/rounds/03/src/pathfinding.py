"""Shortest path computation with Dijkstra's algorithm on the subway graph."""

from minpq import MinPQ

# Composite-score penalty (in meters) added per transfer in comprehensive mode.
TRANSFER_PENALTY_M = 1000.0
# Penalty (in meters) added per edge that is not on a preferred line.
PREFERENCE_PENALTY_M = 500.0


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of "shortest_distance", "least_transfer", "comprehensive".
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: List of preferred line names.
    """

    MODES = ("shortest_distance", "least_transfer", "comprehensive")

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []

    def validate(self):
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in self.MODES:
            raise ValueError(f"Unsupported query mode '{self.mode}'")
        if self.max_transfers is not None:
            if not isinstance(self.max_transfers, int) or self.max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")


class ShortestPath:
    """Dijkstra-based single-source shortest path search.

    The search uses a heap-based priority queue (MinPQ), giving
    O((V + E) log V) time. The priority of a station depends on the mode:

    - shortest_distance: (distance + preference penalty, stations passed, transfers)
      i.e. the shortest distance in meters, with fewer stations passed as tie-breaker.
    - least_transfer:    (transfers, distance + preference penalty, stations passed)
    - comprehensive:     (distance + preference penalty + TRANSFER_PENALTY_M * transfers,
                          transfers, stations passed)

    A transfer is counted whenever the line of an edge differs from the
    line of the edge that arrived at the same station.

    Attributes:
        dist_to: dict mapping reachable station numbers to the travelled distance (meters).
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.config.validate()
        self.dist_to = {}
        self._transfers = {}
        self._hops = {}
        self._penalty = {}
        self._key = {}
        self._edge_to = {}
        self._run()

    def _key_of(self, distance, transfers, penalty, hops):
        """Compute the priority key for a label according to the query mode."""
        total = distance + penalty
        mode = self.config.mode
        if mode == "least_transfer":
            return (transfers, total, hops)
        if mode == "comprehensive":
            return (total + TRANSFER_PENALTY_M * transfers, transfers, hops)
        return (total, hops, transfers)

    def _run(self):
        """Execute Dijkstra's algorithm from the source vertex."""
        if not self.graph.has_vertex(self.source):
            return

        self.dist_to[self.source] = 0.0
        self._transfers[self.source] = 0
        self._hops[self.source] = 0
        self._penalty[self.source] = 0.0
        self._key[self.source] = self._key_of(0.0, 0, 0.0, 0)

        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        pq = MinPQ()
        pq.insert(self._key[self.source], self.source)
        done = set()

        while not pq.is_empty():
            _, u = pq.del_min()
            if u in done:
                continue
            done.add(u)

            incoming = self._edge_to.get(u)
            prev_line = incoming.line if incoming is not None else None

            for edge in self.graph.adj(u):
                v = edge.dest
                if v in done:
                    continue

                transfers = self._transfers[u]
                if prev_line is not None and edge.line != prev_line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue

                penalty = self._penalty[u]
                if preferred and edge.line not in preferred:
                    penalty += PREFERENCE_PENALTY_M

                distance = self.dist_to[u] + edge.weight
                hops = self._hops[u] + 1
                key = self._key_of(distance, transfers, penalty, hops)

                if v not in self._key or key < self._key[v]:
                    self.dist_to[v] = distance
                    self._transfers[v] = transfers
                    self._hops[v] = hops
                    self._penalty[v] = penalty
                    self._key[v] = key
                    self._edge_to[v] = edge
                    pq.insert(key, v)

    def has_path_to(self, target):
        """Return True if target is reachable from the source."""
        return target in self._key

    def path_with_edges(self, target):
        """Return the station numbers and edges of the path from source to target.

        Returns:
            tuple: (list of station numbers from source to target, list of Edge).
            If the target is unreachable, returns ([], []).
        """
        if not self.has_path_to(target):
            return [], []
        nodes = [target]
        edges = []
        current = target
        while current != self.source:
            edge = self._edge_to[current]
            edges.append(edge)
            current = edge.source
            nodes.append(current)
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of transfers on the path to target (0 if unreachable)."""
        return self._transfers.get(target, 0)
