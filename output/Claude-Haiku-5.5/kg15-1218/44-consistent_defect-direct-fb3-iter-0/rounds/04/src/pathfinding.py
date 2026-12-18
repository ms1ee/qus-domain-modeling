"""Path calculation: priority queue, path configuration and Dijkstra's algorithm.

Search states are pairs ``(station number, line of the last edge)``. Tracking the
line allows transfers to be counted exactly and enforces the maximum transfer
limit. Each state is settled once, which keeps the algorithm a correct Dijkstra
search with non-negative costs.
"""

import heapq
import itertools

from fare_calculator import MINUTES_PER_KM, MINUTES_PER_TRANSFER


MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Cost weights used by the individual modes.
TRANSFER_COST_WEIGHT = 1e9          # lexicographic weight of one transfer (least_transfer)
NON_PREFERRED_PENALTY_METERS = 2000.0   # shortest_distance: penalty per non-preferred edge
NON_PREFERRED_PENALTY_WEIGHT = 1000.0   # least_transfer: penalty per non-preferred edge
NON_PREFERRED_PENALTY_MINUTES = 2.0     # comprehensive: penalty per non-preferred edge


class MinPQ:
    """Min priority queue implemented on top of a binary heap.

    Items with equal priority are returned in insertion order, so items do not
    need to be comparable.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, item, priority):
        """Insert ``item`` with the given numeric ``priority``."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self):
        """Remove and return the item with the smallest priority."""
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        return heapq.heappop(self._heap)[2]

    def min_priority(self):
        """Return the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("min_priority from an empty priority queue")
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer`` or ``comprehensive``.
        max_transfers: Maximum allowed number of transfers, or None for unlimited.
        preferred_lines: List of preferred line names (soft preference).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class _DistanceMap(dict):
    """Distance mapping where unknown stations default to infinity."""

    def __missing__(self, key):
        return float("inf")


class _Label:
    """Best-known information about one search state."""

    __slots__ = ("node", "line", "cost", "distance", "transfers", "prev", "edge")

    def __init__(self, node, line, cost, distance, transfers, prev, edge):
        self.node = node
        self.line = line
        self.cost = cost
        self.distance = distance
        self.transfers = transfers
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Dijkstra-based optimal path calculation from a single source station.

    Attributes:
        dist_to: Mapping of station number to the real travelled distance in
            meters along the chosen path. Unreached stations map to infinity.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = _DistanceMap()
        self._transfers_to = {}
        self._labels = {}
        self._best_state = {}
        self._preferred = set(self.config.preferred_lines)
        self._run()

    # -- cost model ----------------------------------------------------------

    def _step_cost(self, edge, is_transfer):
        """Return the search cost of traversing ``edge`` under the configured mode."""
        penalty = bool(self._preferred) and edge.line not in self._preferred
        mode = self.config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            cost = float(edge.distance)
            if penalty:
                cost += NON_PREFERRED_PENALTY_METERS
            return cost
        if mode == MODE_LEAST_TRANSFER:
            cost = float(edge.distance)
            if is_transfer:
                cost += TRANSFER_COST_WEIGHT
            if penalty:
                cost += NON_PREFERRED_PENALTY_WEIGHT
            return cost
        # Comprehensive: composite score expressed in estimated minutes.
        cost = edge.distance / 1000.0 * MINUTES_PER_KM
        if is_transfer:
            cost += MINUTES_PER_TRANSFER
        if penalty:
            cost += NON_PREFERRED_PENALTY_MINUTES
        return cost

    # -- search --------------------------------------------------------------

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line) states."""
        max_transfers = self.config.max_transfers
        start = (self.source, None)
        self._labels[start] = _Label(self.source, None, 0.0, 0, 0, None, None)

        pq = MinPQ()
        pq.insert(start, 0.0)
        settled = set()

        while not pq.is_empty():
            state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            label = self._labels[state]
            node, last_line = state

            for edge in self.graph.adj(node):
                is_transfer = last_line is not None and edge.line != last_line
                transfers = label.transfers + (1 if is_transfer else 0)
                if max_transfers is not None and transfers > max_transfers:
                    continue
                new_state = (edge.dest, edge.line)
                if new_state in settled:
                    continue
                new_cost = label.cost + self._step_cost(edge, is_transfer)
                existing = self._labels.get(new_state)
                if existing is None or new_cost < existing.cost:
                    self._labels[new_state] = _Label(
                        edge.dest,
                        edge.line,
                        new_cost,
                        label.distance + edge.distance,
                        transfers,
                        state,
                        edge,
                    )
                    pq.insert(new_state, new_cost)

        # Choose the best state for every station (all labels are settled here).
        for state, label in self._labels.items():
            current = self._best_state.get(label.node)
            if current is None:
                self._best_state[label.node] = state
                continue
            best = self._labels[current]
            if (label.cost, label.distance) < (best.cost, best.distance):
                self._best_state[label.node] = state

        # Every station starts at infinity; reachable stations get their distance.
        for node in self.graph.vertices():
            self.dist_to[node] = float("inf")
        for node, state in self._best_state.items():
            label = self._labels[state]
            self.dist_to[node] = label.distance
            self._transfers_to[node] = label.transfers

    # -- queries -------------------------------------------------------------

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the configured constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the backtracked station and edge sequences for ``target``.

        The sequences are produced by walking back from the target to the source,
        so the first station is the target and the last is the source (display
        order "end to start"). The edge list is in the same backtracking order.

        Returns:
            tuple[list[int], list[Edge]]: Station numbers starting at the target
            and ending at the source, plus the edges in the same order. If the
            target is unreachable, returns ``([], [])``.
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []
        nodes = []
        edges = []
        while True:
            label = self._labels[state]
            nodes.append(label.node)
            if label.prev is None:
                break
            edges.append(label.edge)
            state = label.prev
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line transfers on the chosen path to ``target``.

        Returns:
            int: The transfer count, or -1 if the target is unreachable.
        """
        return self._transfers_to.get(target, -1)
