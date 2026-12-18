"""Shortest path computation for the subway network.

Dijkstra's algorithm runs on search states (station, arriving line). This allows
exact transfer counting: a transfer happens whenever the line of the arriving edge
differs from the line of the next edge. The priority queue is a binary heap
(MinPQ), giving O((V+E) log V) complexity.

Path query modes:
    shortest_distance : minimise total distance
    least_transfer    : minimise number of transfers, then distance
    comprehensive     : distance plus a penalty per transfer (composite score)
"""

import heapq
import itertools

TRANSFER_PENALTY_METERS = 1500.0        # composite score: one transfer ~ 1.5 km
LINE_PREFERENCE_PENALTY_METERS = 500.0  # cost added when using a non-preferred line

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum allowed number of transfers, or None for no limit.
        preferred_lines: list of line names that are preferred.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []

    def validate(self):
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{self.mode}', expected one of {', '.join(VALID_MODES)}")
        if self.max_transfers is not None:
            if isinstance(self.max_transfers, bool) or not isinstance(self.max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if self.max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")


class MinPQ:
    """Binary-heap min priority queue.

    Items with equal priority are returned in insertion order.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, item, priority):
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self):
        """Remove and return the item with the smallest priority."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        _, _, item = heapq.heappop(self._heap)
        return item

    def min_priority(self):
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self):
        return not self._heap

    def size(self):
        return len(self._heap)

    def __len__(self):
        return len(self._heap)


class _SearchState:
    """Best known information for one search state (station, arriving line)."""

    __slots__ = ("dist", "transfers", "penalty", "cost", "prev", "edge")

    def __init__(self, dist, transfers, penalty, cost, prev, edge):
        self.dist = dist              # actual distance in meters from the source
        self.transfers = transfers    # number of transfers so far
        self.penalty = penalty        # line preference penalty accumulated so far
        self.cost = cost              # comparison key for the current mode
        self.prev = prev              # previous state key (None for the source)
        self.edge = edge              # edge used to reach this state (None for the source)


class ShortestPath:
    """Single-source shortest path computed with Dijkstra's algorithm.

    Attributes:
        dist_to: dict station number -> actual distance (meters) of the best path.
    """

    def __init__(self, graph, source, config=None):
        self.config = config if config is not None else PathfindingConfig()
        self.config.validate()
        if not graph.has_vertex(source):
            raise ValueError(f"unknown source station number {source}")
        self.graph = graph
        self.source = source
        self.dist_to = {}
        self._states = {}   # state key (station, line) -> _SearchState
        self._best = {}     # station number -> best state key
        self._run()

    def _cost(self, dist, transfers, penalty):
        """Comparison key for a state according to the configured mode."""
        effective = dist + penalty
        mode = self.config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            return (effective,)
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, effective)
        # comprehensive: composite score
        return (effective + transfers * TRANSFER_PENALTY_METERS,)

    def _run(self):
        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        start_key = (self.source, None)
        start_cost = self._cost(0.0, 0, 0.0)
        self._states[start_key] = _SearchState(0.0, 0, 0.0, start_cost, None, None)

        pq = MinPQ()
        pq.insert(start_key, start_cost)
        settled = set()

        while not pq.is_empty():
            key = pq.del_min()
            if key in settled:
                continue
            settled.add(key)

            state = self._states[key]
            node, arrival_line = key

            for edge in self.graph.adj(node):
                nxt = edge.other(node)
                line = edge.line

                transfers = state.transfers
                if arrival_line is not None and line != arrival_line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue

                penalty = state.penalty
                if preferred and line not in preferred:
                    penalty += LINE_PREFERENCE_PENALTY_METERS

                dist = state.dist + edge.weight
                cost = self._cost(dist, transfers, penalty)

                next_key = (nxt, line)
                if next_key in settled:
                    continue
                old = self._states.get(next_key)
                if old is None or cost < old.cost:
                    self._states[next_key] = _SearchState(dist, transfers, penalty, cost, key, edge)
                    pq.insert(next_key, cost)

        # Pick the best state for every station.
        for key, state in self._states.items():
            node = key[0]
            best_key = self._best.get(node)
            if best_key is None or state.cost < self._states[best_key].cost:
                self._best[node] = key
        for node, key in self._best.items():
            self.dist_to[node] = self._states[key].dist

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the current configuration."""
        return target in self._best

    def _best_state(self, target):
        if target not in self._best:
            raise ValueError(f"no path from {self.source} to {target}")
        return self._best[target]

    def path_with_edges(self, target):
        """Return (station numbers, edges) of the best path from source to target.

        The station list starts with the source and ends with the target. The edge
        list has one fewer element and edges[i] connects nodes[i] and nodes[i+1].
        """
        key = self._best_state(target)
        nodes = []
        edges = []
        while True:
            state = self._states[key]
            nodes.append(key[0])
            if state.prev is None:
                break
            edges.append(state.edge)
            key = state.prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of transfers on the best path to ``target``."""
        return self._states[self._best_state(target)].transfers


def find_route(graph, source, target, config=None):
    """Compute the best route between two station numbers.

    Returns:
        dict with keys "nodes" (station numbers), "edges" (Edge objects),
        "distance" (meters) and "transfers" (count).

    Raises:
        ValueError: if no route exists under the configuration.
    """
    sp = ShortestPath(graph, source, config)
    if not sp.has_path_to(target):
        raise ValueError("no route found between the stations under the current settings")
    nodes, edges = sp.path_with_edges(target)
    return {
        "nodes": nodes,
        "edges": edges,
        "distance": sp.dist_to[target],
        "transfers": sp.get_transfer_count(target),
    }
