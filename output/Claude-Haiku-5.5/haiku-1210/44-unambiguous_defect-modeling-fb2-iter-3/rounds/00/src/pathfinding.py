"""Shortest path computation on the subway graph.

Dijkstra's algorithm is run over states ``(station number, line)`` so that
line changes (transfers) can be counted and penalised. A binary heap based
priority queue (``MinPQ``) gives O((V+E) log V) behaviour.

Modes:
    shortest_distance : minimise the total distance in meters.
    least_transfer    : minimise transfers first, then non-preferred line
                        usage, then distance.
    comprehensive     : minimise distance plus a penalty per transfer and per
                        non-preferred line segment.
"""

import heapq
import itertools

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Penalties (expressed in meters) used by the comprehensive mode.
TRANSFER_PENALTY_METERS = 1000.0
NON_PREFERRED_LINE_PENALTY_METERS = 300.0


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum number of transfers allowed, or None for no limit.
        preferred_lines: list of line names that are preferred.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown path mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = [str(line) for line in preferred_lines] if preferred_lines else []

    def __repr__(self):
        return (f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
                f"preferred_lines={self.preferred_lines!r})")


class MinPQ:
    """Min priority queue implemented on top of a binary heap.

    Items are stored as ``(key, sequence, value)`` so that equal keys never
    force a comparison of the values themselves.
    """

    def __init__(self):
        self.heap = []
        self._sequence = itertools.count()

    @property
    def size(self):
        """Number of items currently in the queue."""
        return len(self.heap)

    def __len__(self):
        return len(self.heap)

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self.heap

    def insert(self, key, value):
        """Insert ``value`` with priority ``key`` (O(log n))."""
        heapq.heappush(self.heap, (key, next(self._sequence), value))

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self.heap:
            raise IndexError("min_key on empty MinPQ")
        return self.heap[0][0]

    def del_min(self):
        """Remove and return ``(key, value)`` with the smallest key (O(log n))."""
        if not self.heap:
            raise IndexError("del_min on empty MinPQ")
        key, _, value = heapq.heappop(self.heap)
        return key, value


class _Label:
    """Best known label of a search state (station, line)."""

    __slots__ = ("node", "line", "distance", "transfers", "pref_misses", "cost", "prev", "edge")

    def __init__(self, node, line, distance, transfers, pref_misses, cost, prev, edge):
        self.node = node
        self.line = line
        self.distance = distance
        self.transfers = transfers
        self.pref_misses = pref_misses
        self.cost = cost
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Dijkstra-based path finder computed from a single source station.

    Attributes:
        dist_to: dict mapping station number -> travelled distance (meters)
            of the chosen path to that station.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Unknown source station number {source}")
        self._graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._best = {}
        self._run()

    # ----- cost model -----------------------------------------------------
    def _cost(self, distance, transfers, pref_misses):
        mode = self.config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            return distance
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, pref_misses, distance)
        return (distance
                + TRANSFER_PENALTY_METERS * transfers
                + NON_PREFERRED_LINE_PENALTY_METERS * pref_misses)

    # ----- Dijkstra -------------------------------------------------------
    def _run(self):
        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        start_state = (self.source, None)
        start = _Label(self.source, None, 0.0, 0, 0, self._cost(0.0, 0, 0), None, None)
        labels = {start_state: start}
        queue = MinPQ()
        queue.insert(start.cost, start_state)
        settled = set()
        best = {}

        while not queue.is_empty():
            _, state = queue.del_min()
            if state in settled:
                continue
            settled.add(state)
            label = labels[state]
            if label.node not in best:
                best[label.node] = label
                self.dist_to[label.node] = label.distance

            for neighbor, edge in self._graph.neighbors(label.node):
                transfers = label.transfers
                if label.line is not None and edge.line != label.line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue
                next_state = (neighbor, edge.line)
                if next_state in settled:
                    continue
                pref_misses = label.pref_misses
                if preferred and edge.line not in preferred:
                    pref_misses += 1
                distance = label.distance + edge.weight
                cost = self._cost(distance, transfers, pref_misses)
                existing = labels.get(next_state)
                if existing is None or cost < existing.cost:
                    labels[next_state] = _Label(neighbor, edge.line, distance, transfers,
                                                pref_misses, cost, label, edge)
                    queue.insert(cost, next_state)

        self._best = best

    # ----- queries --------------------------------------------------------
    def has_path_to(self, target):
        """Return True if ``target`` is reachable from the source."""
        return target in self._best

    def path_with_edges(self, target):
        """Return ``(station numbers, edges)`` of the path from source to target.

        Returns ``([], [])`` if the target is unreachable. For a path with n
        edges, n+1 station numbers are returned.
        """
        label = self._best.get(target)
        if label is None:
            return [], []
        nodes = []
        edges = []
        current = label
        while current.prev is not None:
            nodes.append(current.node)
            edges.append(current.edge)
            current = current.prev
        nodes.append(current.node)
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to ``target`` (0 if unreachable)."""
        label = self._best.get(target)
        return label.transfers if label is not None else 0


def find_transfers(nodes, edges):
    """Identify transfer points along a path.

    Returns:
        A list of dicts with keys ``index`` (position in ``nodes``),
        ``station_number``, ``from_line`` and ``to_line``.
    """
    transfers = []
    for i in range(1, len(edges)):
        previous_line = edges[i - 1].line
        current_line = edges[i].line
        if previous_line != current_line:
            transfers.append({
                "index": i,
                "station_number": nodes[i],
                "from_line": previous_line,
                "to_line": current_line,
            })
    return transfers
