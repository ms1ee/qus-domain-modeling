"""Shortest-path computation over the subway graph.

Dijkstra's algorithm is run over states ``(station number, current line)`` so that
line transfers can be counted and penalised correctly. The public ``dist_to``
mapping is keyed by station number, as required by the interface.
"""

import heapq
import itertools

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")

# Composite-score penalty (in meters) added for every transfer in ``comprehensive`` mode.
TRANSFER_PENALTY_M = 1000.0

# Penalty (in meters) added for every ride on a non-preferred line when preferences
# are set. It is large so that a route entirely on the preferred line is chosen
# whenever one exists.
PREFERENCE_PENALTY_M = 100000.0


class MinPQ:
    """Binary-heap based minimum priority queue (lazy deletion friendly).

    Items with equal keys are dequeued in insertion order.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert an item with a comparable key."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return the item with the smallest key."""
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        _, _, item = heapq.heappop(self._heap)
        return item

    def min(self):
        """Return the item with the smallest key without removing it."""
        if not self._heap:
            raise IndexError("min from an empty priority queue")
        return self._heap[0][2]

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("min_key from an empty priority queue")
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    def size(self):
        """Return the number of queued items."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: maximum number of allowed transfers, or None for no limit.
        preferred_lines: list of line names preferred by the passenger.
    """

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            max_transfers = int(max_transfers)
            if max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []


class ShortestPath:
    """Single-source shortest paths with Dijkstra's algorithm.

    The cost of a partial route is a tuple whose meaning depends on the mode:
        shortest_distance : (distance, 0)
        least_transfer    : (transfers, distance)
        comprehensive     : (distance + TRANSFER_PENALTY_M * transfers, 0)
    Every component grows monotonically along an edge, so Dijkstra is correct.

    Args:
        graph: a ``models.Graph`` instance.
        source: station number of the origin.
        config: optional ``PathfindingConfig``.
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        # Public: best actual distance (meters) to each reachable station.
        self.dist_to = {}
        # Internal per-state bookkeeping.
        self._cost = {}
        self._effective = {}
        self._actual = {}
        self._transfers = {}
        self._parent = {}
        self._best_state = {}
        self._search()

    # ----- cost model --------------------------------------------------------
    def _cost_of(self, effective, transfers):
        mode = self.config.mode
        if mode == "least_transfer":
            return (transfers, effective)
        if mode == "comprehensive":
            return (effective + TRANSFER_PENALTY_M * transfers, 0.0)
        return (effective, 0.0)

    # ----- Dijkstra ----------------------------------------------------------
    def _search(self):
        start = (self.source, None)
        self._cost[start] = self._cost_of(0.0, 0)
        self._effective[start] = 0.0
        self._actual[start] = 0.0
        self._transfers[start] = 0

        queue = MinPQ()
        queue.insert(self._cost[start], start)
        done = set()
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        while not queue.is_empty():
            state = queue.del_min()
            if state in done:
                continue
            done.add(state)
            station, line = state
            eff_u = self._effective[state]
            act_u = self._actual[state]
            trans_u = self._transfers[state]

            for edge in self.graph.adj(station):
                transfer = line is not None and edge.line != line
                trans_v = trans_u + (1 if transfer else 0)
                if max_transfers is not None and trans_v > max_transfers:
                    continue
                nxt = (edge.dest, edge.line)
                if nxt in done:
                    continue
                penalty = PREFERENCE_PENALTY_M if preferred and edge.line not in preferred else 0.0
                eff_v = eff_u + edge.distance + penalty
                cost_v = self._cost_of(eff_v, trans_v)
                old = self._cost.get(nxt)
                if old is None or cost_v < old:
                    self._cost[nxt] = cost_v
                    self._effective[nxt] = eff_v
                    self._actual[nxt] = act_u + edge.distance
                    self._transfers[nxt] = trans_v
                    self._parent[nxt] = (state, edge)
                    queue.insert(cost_v, nxt)

        # Pick the best state for every reached station.
        for state, cost in self._cost.items():
            station = state[0]
            current = self._best_state.get(station)
            if current is None or cost < self._cost[current]:
                self._best_state[station] = state
        for station, state in self._best_state.items():
            self.dist_to[station] = self._actual[state]

    # ----- queries -----------------------------------------------------------
    def has_path(self, target):
        """Return True if ``target`` is reachable from the source under the constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Backtrack the optimal path to ``target``.

        Returns:
            (stations, edges): ``stations`` is the list of station numbers from the
            source to the target (inclusive); ``edges`` is the list of traversed
            ``Edge`` objects in the same order. Unreachable targets yield ``([], [])``.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        stations = [state[0]]
        edges = []
        while self._parent.get(state) is not None:
            previous, edge = self._parent[state]
            edges.append(edge)
            stations.append(previous[0])
            state = previous
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes along the optimal path to ``target``."""
        _, edges = self.path_with_edges(target)
        return sum(1 for prev, nxt in zip(edges, edges[1:]) if prev.line != nxt.line)
