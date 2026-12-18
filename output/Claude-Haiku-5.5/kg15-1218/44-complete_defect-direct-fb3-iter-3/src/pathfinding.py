"""Shortest path computation for the subway network.

The module implements:
  * ``MinPQ``: a binary min-heap used as the priority queue of Dijkstra's
    algorithm (giving O((V+E) log V) overall complexity).
  * ``PathfindingConfig``: query configuration (mode, transfer limit,
    preferred lines).
  * ``ShortestPath``: Dijkstra's algorithm over (station, arrival line) states,
    which allows transfers at multi-line interchange stations to be counted
    and constrained explicitly.
"""

from models import Graph  # noqa: F401  (used for documentation / type reference)

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Extra cost (in meters-equivalent) added for every transfer in comprehensive mode.
TRANSFER_PENALTY_M = 500.0
# Extra cost added for riding a line that is not in the preferred-line list.
PREFERENCE_PENALTY_M = 300.0


class PathNotFoundError(Exception):
    """Raised when no path exists under the given constraints."""


class MinPQ:
    """Binary min-heap priority queue.

    Keys must be mutually comparable (tuples of numbers are used here).
    Insertion and removal of the minimum both run in O(log n).
    """

    def __init__(self):
        self._keys = []
        self._items = []

    def __len__(self):
        return len(self._keys)

    def is_empty(self):
        """Return True if the queue holds no elements."""
        return not self._keys

    def insert(self, key, item):
        """Insert ``item`` with priority ``key``."""
        self._keys.append(key)
        self._items.append(item)
        self._swim(len(self._keys) - 1)

    def min(self):
        """Return (key, item) with the smallest key without removing it."""
        if self.is_empty():
            raise IndexError("priority queue is empty")
        return self._keys[0], self._items[0]

    def del_min(self):
        """Remove and return (key, item) with the smallest key."""
        if self.is_empty():
            raise IndexError("priority queue is empty")
        min_key, min_item = self._keys[0], self._items[0]
        last_key = self._keys.pop()
        last_item = self._items.pop()
        if self._keys:
            self._keys[0] = last_key
            self._items[0] = last_item
            self._sink(0)
        return min_key, min_item

    def _swap(self, i, j):
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._items[i], self._items[j] = self._items[j], self._items[i]

    def _swim(self, k):
        """Move the element at index ``k`` up until heap order holds."""
        while k > 0:
            parent = (k - 1) // 2
            if self._keys[k] < self._keys[parent]:
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sink(self, k):
        """Move the element at index ``k`` down until heap order holds."""
        n = len(self._keys)
        while True:
            left = 2 * k + 1
            right = left + 1
            smallest = k
            if left < n and self._keys[left] < self._keys[smallest]:
                smallest = left
            if right < n and self._keys[right] < self._keys[smallest]:
                smallest = right
            if smallest == k:
                break
            self._swap(k, smallest)
            k = smallest


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum number of allowed transfers, or None for no limit.
        preferred_lines: List of line names the passenger prefers to ride.
            Riding other lines incurs an additional cost. Empty means no preference.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode {mode!r}; expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class _Label:
    """Best known information for one search state (station, arrival line)."""

    __slots__ = ("cost", "distance", "penalized", "transfers", "edge", "prev")

    def __init__(self, cost, distance, penalized, transfers, edge, prev):
        self.cost = cost              # comparable key used by the priority queue
        self.distance = distance      # real travelled distance in meters
        self.penalized = penalized    # distance including preference penalties
        self.transfers = transfers    # number of line changes so far
        self.edge = edge              # Edge used to reach this state (None for source)
        self.prev = prev              # previous state (None for source)


class ShortestPath:
    """Dijkstra-based optimal path finder from a single source station.

    The search runs over states ``(station_number, line)`` where ``line`` is the
    line the passenger arrived on (``None`` at the source). Changing lines at a
    station is a transfer, so multi-line interchange stations are handled
    naturally and transfers can be counted and limited.

    Attributes:
        dist_to: dict mapping station number -> real distance in meters of the
            best path found to that station under the configured mode.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"source station {source!r} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._labels = {}   # state -> _Label
        self._best = {}     # station number -> best state
        self._run()

    # ----- cost model --------------------------------------------------------
    def _edge_penalty(self, edge):
        """Distance of an edge including the line-preference penalty."""
        if self.config.preferred_lines and edge.line not in self.config.preferred_lines:
            return float(edge.weight) + PREFERENCE_PENALTY_M
        return float(edge.weight)

    def _make_key(self, penalized, transfers):
        """Build the comparable cost key for the configured mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, penalized)
        if mode == MODE_COMPREHENSIVE:
            return (penalized + TRANSFER_PENALTY_M * transfers,)
        return (penalized,)

    # ----- Dijkstra ----------------------------------------------------------
    def _run(self):
        start_state = (self.source, None)
        self._labels[start_state] = _Label(
            cost=self._make_key(0.0, 0),
            distance=0,
            penalized=0.0,
            transfers=0,
            edge=None,
            prev=None,
        )

        pq = MinPQ()
        pq.insert(self._labels[start_state].cost, start_state)
        settled = set()
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue  # stale queue entry
            settled.add(state)

            label = self._labels[state]
            vertex, current_line = state

            for edge in self.graph.adj(vertex):
                nxt = edge.other(vertex)
                if nxt == vertex:
                    continue  # ignore self loops

                is_transfer = current_line is not None and edge.line != current_line
                transfers = label.transfers + (1 if is_transfer else 0)
                if max_transfers is not None and transfers > max_transfers:
                    continue

                new_state = (nxt, edge.line)
                if new_state in settled:
                    continue

                penalized = label.penalized + self._edge_penalty(edge)
                cost = self._make_key(penalized, transfers)
                existing = self._labels.get(new_state)
                if existing is None or cost < existing.cost:
                    self._labels[new_state] = _Label(
                        cost=cost,
                        distance=label.distance + edge.weight,
                        penalized=penalized,
                        transfers=transfers,
                        edge=edge,
                        prev=state,
                    )
                    pq.insert(cost, new_state)

        self._select_best_states()

    def _select_best_states(self):
        """Pick, for every station, the search state with the lowest cost."""
        for state, label in self._labels.items():
            vertex = state[0]
            current = self._best.get(vertex)
            if current is None or label.cost < self._labels[current].cost:
                self._best[vertex] = state
        for vertex, state in self._best.items():
            self.dist_to[vertex] = self._labels[state].distance

    # ----- public queries ----------------------------------------------------
    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the configured constraints."""
        return target in self._best

    def _best_state_for(self, target):
        if target not in self._best:
            raise PathNotFoundError(
                f"no path from station {self.source!r} to station {target!r} "
                f"under the current constraints"
            )
        return self._best[target]

    def path_with_edges(self, target):
        """Return the station sequence and edge sequence from source to target.

        Returns:
            tuple: (list of station numbers from source to target,
                    list of Edge objects traversed between them).

        Raises:
            PathNotFoundError: If the target cannot be reached.
        """
        state = self._best_state_for(target)
        nodes = []
        edges = []
        while True:
            label = self._labels[state]
            nodes.append(state[0])
            if label.prev is None:
                break
            edges.append(label.edge)
            state = label.prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def path_to(self, target):
        """Return only the station sequence from source to target."""
        return self.path_with_edges(target)[0]

    def get_transfer_count(self, target):
        """Return the number of line changes on the best path to ``target``."""
        return self._labels[self._best_state_for(target)].transfers

    def get_distance(self, target):
        """Return the real distance in meters of the best path to ``target``."""
        return self._labels[self._best_state_for(target)].distance
