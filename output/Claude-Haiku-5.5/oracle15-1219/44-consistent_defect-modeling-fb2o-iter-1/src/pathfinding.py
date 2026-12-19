"""Shortest path computation with Dijkstra's algorithm on the subway graph.

The search runs over states (station, line of the arriving edge). Because a
transfer is charged only when the line changes, this state space makes the
transfer count exact for every query mode: a station reached on one line can
never hide a better continuation reached on another line.
"""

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
    """Dijkstra-based single-source path search over a directed graph.

    The search uses a heap-based priority queue (MinPQ), giving
    O((V + E) log V) time over the (station, arriving line) state space.
    The priority of a label depends on the mode:

    - shortest_distance: (distance + preference penalty, stations passed, transfers)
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
        self._labels = {}
        self._best = {}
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
        """Execute Dijkstra's algorithm over (station, arriving line) states."""
        if not self.graph.has_vertex(self.source):
            return

        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        start = (self.source, None)
        self._labels[start] = {
            "key": self._key_of(0.0, 0, 0.0, 0),
            "dist": 0.0,
            "transfers": 0,
            "hops": 0,
            "penalty": 0.0,
            "prev": None,
            "edge": None,
        }

        pq = MinPQ()
        pq.insert(self._labels[start]["key"], start)
        done = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in done:
                continue
            done.add(state)

            station, in_line = state
            current = self._labels[state]

            for edge in self.graph.adj(station):
                nxt_station = edge.dest
                transfers = current["transfers"]
                if in_line is not None and edge.line != in_line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue

                penalty = current["penalty"]
                if preferred and edge.line not in preferred:
                    penalty += PREFERENCE_PENALTY_M

                distance = current["dist"] + edge.weight
                hops = current["hops"] + 1
                key = self._key_of(distance, transfers, penalty, hops)

                nxt_state = (nxt_station, edge.line)
                if nxt_state in done:
                    continue
                old = self._labels.get(nxt_state)
                if old is None or key < old["key"]:
                    self._labels[nxt_state] = {
                        "key": key,
                        "dist": distance,
                        "transfers": transfers,
                        "hops": hops,
                        "penalty": penalty,
                        "prev": state,
                        "edge": edge,
                    }
                    pq.insert(key, nxt_state)

        # Pick the best label per station for reporting.
        for state, label in self._labels.items():
            station = state[0]
            if station not in self._best or label["key"] < self._labels[self._best[station]]["key"]:
                self._best[station] = state
        for station, state in self._best.items():
            self.dist_to[station] = self._labels[state]["dist"]
            self._transfers[station] = self._labels[state]["transfers"]

    def has_path_to(self, target):
        """Return True if target is reachable from the source."""
        return target in self._best

    def path_with_edges(self, target):
        """Return the station numbers and edges of the path from source to target.

        Returns:
            tuple: (list of station numbers from source to target, list of Edge).
            If the target is unreachable, returns ([], []).
        """
        state = self._best.get(target)
        if state is None:
            return [], []
        nodes = []
        edges = []
        while state is not None:
            label = self._labels[state]
            nodes.append(state[0])
            if label["edge"] is not None:
                edges.append(label["edge"])
            state = label["prev"]
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of transfers on the path to target (0 if unreachable)."""
        return self._transfers.get(target, 0)
