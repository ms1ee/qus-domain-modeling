"""Shortest-path computation on the subway graph using Dijkstra's algorithm.

Supported query modes:
    shortest_distance: minimise total travelled distance (meters).
    least_transfer:    minimise number of line changes, then distance.
    comprehensive:     distance plus a penalty for each transfer.

Optional constraints:
    max_transfers:   paths requiring more line changes are pruned.
    preferred_lines: edges on non-preferred lines receive a penalty, so
                     preferred lines are chosen when they are reasonable.
"""

from min_pq import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance (meters) added per transfer in comprehensive mode.
TRANSFER_PENALTY_M = 1000.0
# Equivalent distance (meters) added per edge on a non-preferred line.
PREFERENCE_PENALTY_M = 500.0


class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed line changes, or None for unlimited.
        preferred_lines: List of preferred line names.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if not isinstance(max_transfers, int) or isinstance(max_transfers, bool) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []


class ShortestPath:
    """Single-source shortest paths computed with Dijkstra's algorithm.

    Attributes:
        dist_to: dict mapping reachable station number to the actual travelled
            distance (meters) of the chosen path.
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._effective = {}   # distance including preference penalties
        self._cost = {}        # priority key used by the queue
        self._transfers = {}   # transfer count along the chosen path
        self._last_line = {}   # line of the edge used to reach the vertex
        self._edge_to = {}     # predecessor edge in the shortest-path tree
        self._run()

    def _key(self, effective, transfers):
        """Build the priority key for a label according to the query mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, effective)
        if mode == MODE_COMPREHENSIVE:
            return effective + TRANSFER_PENALTY_M * transfers
        return effective

    def _run(self):
        if not self.graph.has_vertex(self.source):
            raise ValueError(f"Source vertex {self.source} is not in the graph")

        s = self.source
        self.dist_to[s] = 0
        self._effective[s] = 0
        self._transfers[s] = 0
        self._last_line[s] = None
        self._cost[s] = self._key(0, 0)

        pq = MinPQ()
        pq.insert(s, self._cost[s])
        settled = set()
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        while not pq.is_empty():
            u = pq.delete_min()
            settled.add(u)
            for edge in self.graph.adj(u):
                w = edge.dest
                if w in settled:
                    continue

                # Count a transfer when the line changes at vertex u.
                transfers = self._transfers[u]
                previous_line = self._last_line[u]
                if previous_line is not None and edge.line != previous_line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue

                penalty = 0.0
                if preferred and edge.line not in preferred:
                    penalty = PREFERENCE_PENALTY_M

                effective = self._effective[u] + edge.weight + penalty
                key = self._key(effective, transfers)
                if w in self._cost and not key < self._cost[w]:
                    continue

                self._cost[w] = key
                self._effective[w] = effective
                self.dist_to[w] = self.dist_to[u] + edge.weight
                self._transfers[w] = transfers
                self._last_line[w] = edge.line
                self._edge_to[w] = edge

                if pq.contains(w):
                    pq.decrease_key(w, key)
                else:
                    pq.insert(w, key)

    # ----- queries --------------------------------------------------------
    def has_path(self, target):
        """Return True if ``target`` is reachable from the source."""
        return target in self.dist_to

    def distance_to(self, target):
        """Return the travelled distance (meters) to ``target``.

        Raises:
            ValueError: If the target is unreachable.
        """
        if target not in self.dist_to:
            raise ValueError(f"No path to station number {target}")
        return self.dist_to[target]

    def path_with_edges(self, target):
        """Return the station numbers and edges of the path to ``target``.

        Returns:
            tuple: (list of station numbers from source to target,
                    list of Edge objects along the path).
            If the target is unreachable, ([], []) is returned.
        """
        if target == self.source:
            return [self.source], []
        if target not in self._edge_to:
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
        """Return the number of line changes on the path to ``target``."""
        return self._transfers.get(target, 0)
