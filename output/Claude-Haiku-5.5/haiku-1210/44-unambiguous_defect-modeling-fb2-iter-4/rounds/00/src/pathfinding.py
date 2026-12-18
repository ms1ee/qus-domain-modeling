"""Shortest-path computation for the subway network.

The search is a Dijkstra variant over *states* ``(station_number, line)``,
where ``line`` is the line the traveller arrived on.  This lets the search
count line changes (transfers) exactly, which is required for the
minimum-transfer and maximum-transfer features.

Priority queue: ``MinPQ`` is an indexed binary min-heap, giving the
O((V+E) log V) running time of Dijkstra's algorithm with a priority queue.
"""

from dataclasses import dataclass, field

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance (meters) charged for every transfer in comprehensive mode.
TRANSFER_PENALTY_M = 2000.0
# Soft penalty (meters) charged for every edge outside the preferred lines.
PREFERENCE_PENALTY_M = 300.0


class PathNotFoundError(Exception):
    """Raised when no route satisfies the query constraints."""


class MinPQ:
    """Indexed binary min-heap priority queue.

    Items must be hashable and unique within the queue; priorities must be
    comparable (tuples are supported). Supports decrease-key in O(log n).
    """

    def __init__(self):
        self._items = []
        self._priorities = []
        self._index = {}

    @property
    def size(self):
        """Number of items currently in the queue."""
        return len(self._items)

    def is_empty(self):
        """Return True if the queue has no items."""
        return not self._items

    def contains(self, item):
        """Return True if ``item`` is currently in the queue."""
        return item in self._index

    def priority_of(self, item):
        """Return the priority of an item in the queue."""
        return self._priorities[self._index[item]]

    def insert(self, item, priority):
        """Insert a new item with the given priority."""
        if item in self._index:
            raise ValueError("Item already in priority queue")
        self._items.append(item)
        self._priorities.append(priority)
        self._index[item] = len(self._items) - 1
        self._swim(len(self._items) - 1)

    def decrease_key(self, item, priority):
        """Lower the priority of an item already in the queue."""
        position = self._index[item]
        if priority > self._priorities[position]:
            raise ValueError("New priority is larger than the current one")
        self._priorities[position] = priority
        self._swim(position)

    def min_item(self):
        """Return (item, priority) with the smallest priority without removing it."""
        if self.is_empty():
            raise IndexError("Priority queue is empty")
        return self._items[0], self._priorities[0]

    def del_min(self):
        """Remove and return (item, priority) with the smallest priority."""
        if self.is_empty():
            raise IndexError("Priority queue is empty")
        top_item, top_priority = self._items[0], self._priorities[0]
        last = len(self._items) - 1
        self._swap(0, last)
        self._items.pop()
        self._priorities.pop()
        del self._index[top_item]
        if self._items:
            self._sink(0)
        return top_item, top_priority

    # -- heap helpers ------------------------------------------------------
    def _less(self, i, j):
        return self._priorities[i] < self._priorities[j]

    def _swap(self, i, j):
        if i == j:
            return
        self._items[i], self._items[j] = self._items[j], self._items[i]
        self._priorities[i], self._priorities[j] = self._priorities[j], self._priorities[i]
        self._index[self._items[i]] = i
        self._index[self._items[j]] = j

    def _swim(self, k):
        while k > 0:
            parent = (k - 1) // 2
            if self._less(k, parent):
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sink(self, k):
        n = len(self._items)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._less(child + 1, child):
                child += 1
            if not self._less(child, k):
                break
            self._swap(k, child)
            k = child


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed number of line changes, or None for no limit.
        preferred_lines: List of line names the traveller prefers.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        cleaned = []
        for line in preferred_lines or []:
            text = str(line).strip()
            if text:
                cleaned.append(text)
        self.preferred_lines = cleaned
        self.validate()

    def validate(self):
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in VALID_MODES:
            raise ValueError(
                f"Unknown mode '{self.mode}', choose one of: {', '.join(VALID_MODES)}"
            )
        if self.max_transfers is not None:
            if isinstance(self.max_transfers, bool) or not isinstance(self.max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if self.max_transfers < 0:
                raise ValueError("max_transfers must not be negative")

    def prefers(self, line):
        """Return True if ``line`` is one of the preferred lines (case-insensitive)."""
        if line is None:
            return False
        target = str(line).casefold()
        return any(pref.casefold() == target for pref in self.preferred_lines)

    def is_penalized(self, line):
        """Return True if traversing ``line`` incurs the line-preference penalty."""
        return bool(self.preferred_lines) and not self.prefers(line)


class ShortestPath:
    """Dijkstra shortest-path computation from one source station.

    Attributes:
        source: Source station number.
        dist_to: dict station number -> real distance (meters) of the best
            route found to that station.
        config: The PathfindingConfig in use.
    """

    def __init__(self, graph, source, config=None):
        if source not in graph.number_to_station:
            raise KeyError(f"Unknown source station number {source}")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self._state_dist = {}
        self._state_pen = {}
        self._state_trans = {}
        self._state_prio = {}
        self._edge_to = {}
        self._best_state = {}
        self._run()

    def _priority(self, dist, pen, trans):
        """Build the comparable priority of a state according to the query mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (trans, dist + pen)
        if mode == MODE_COMPREHENSIVE:
            return (dist + pen + TRANSFER_PENALTY_M * trans,)
        return (dist + pen, trans)

    def _run(self):
        start = (self.source, None)
        self._state_dist[start] = 0.0
        self._state_pen[start] = 0.0
        self._state_trans[start] = 0
        start_prio = self._priority(0.0, 0.0, 0)
        self._state_prio[start] = start_prio

        pq = MinPQ()
        pq.insert(start, start_prio)
        settled = set()
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            state, _ = pq.del_min()
            settled.add(state)
            node, line = state
            if node not in self._best_state:
                self._best_state[node] = state
                self.dist_to[node] = self._state_dist[state]

            dist = self._state_dist[state]
            pen = self._state_pen[state]
            trans = self._state_trans[state]

            for edge in self.graph.adjacent(node):
                nxt = edge.other(node)
                new_trans = trans + (1 if line is not None and edge.line != line else 0)
                if max_transfers is not None and new_trans > max_transfers:
                    continue
                new_dist = dist + edge.distance
                new_pen = pen + (PREFERENCE_PENALTY_M if self.config.is_penalized(edge.line) else 0.0)
                nstate = (nxt, edge.line)
                if nstate in settled:
                    continue
                prio = self._priority(new_dist, new_pen, new_trans)
                old = self._state_prio.get(nstate)
                if old is not None and prio >= old:
                    continue
                self._state_dist[nstate] = new_dist
                self._state_pen[nstate] = new_pen
                self._state_trans[nstate] = new_trans
                self._state_prio[nstate] = prio
                self._edge_to[nstate] = (state, edge)
                if pq.contains(nstate):
                    pq.decrease_key(nstate, prio)
                else:
                    pq.insert(nstate, prio)

    def has_path(self, target):
        """Return True if ``target`` is reachable under the query constraints."""
        return target in self._best_state

    def distance_to(self, target):
        """Return the real distance (meters) to ``target``, or None if unreachable."""
        return self.dist_to.get(target)

    def path_with_edges(self, target):
        """Reconstruct the path from the source to ``target``.

        Returns:
            tuple: (list of station numbers from source to target,
                    list of Edge objects along the path).
            Both lists are empty if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        stations = [target]
        edges = []
        while state in self._edge_to:
            prev_state, edge = self._edge_to[state]
            edges.append(edge)
            stations.append(prev_state[0])
            state = prev_state
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the best route to ``target``.

        Returns 0 if the target is unreachable.
        """
        if target not in self._best_state:
            return 0
        return self._state_trans[self._best_state[target]]


@dataclass
class Route:
    """Result of a path query.

    Attributes:
        station_numbers: Station numbers from start to end.
        station_names: Station names from start to end.
        edges: Edges traversed, in order.
        total_distance_m: Total physical distance in meters.
        transfer_count: Number of line changes.
        involved_lines: Unique line names in order of first use.
        transfer_stations: List of (station name, from line, to line) tuples.
        mode: Query mode that produced this route.
    """

    station_numbers: list = field(default_factory=list)
    station_names: list = field(default_factory=list)
    edges: list = field(default_factory=list)
    total_distance_m: float = 0.0
    transfer_count: int = 0
    involved_lines: list = field(default_factory=list)
    transfer_stations: list = field(default_factory=list)
    mode: str = MODE_SHORTEST_DISTANCE


def compute_route(graph, source, target, config=None):
    """Compute a route between two stations.

    Args:
        graph: The subway Graph.
        source: Start station number.
        target: End station number.
        config: Optional PathfindingConfig.

    Returns:
        Route: The computed route.

    Raises:
        PathNotFoundError: If no route satisfies the constraints.
    """
    config = config or PathfindingConfig()
    sp = ShortestPath(graph, source, config)
    if not sp.has_path(target):
        raise PathNotFoundError("No route found between the given stations under the current constraints")

    numbers, edges = sp.path_with_edges(target)
    names = [graph.name_of(n) for n in numbers]

    transfer_stations = []
    for i in range(len(edges) - 1):
        if edges[i].line != edges[i + 1].line:
            transfer_stations.append((names[i + 1], edges[i].line, edges[i + 1].line))

    involved_lines = []
    for edge in edges:
        if edge.line not in involved_lines:
            involved_lines.append(edge.line)

    total = float(sum(edge.distance for edge in edges))
    return Route(
        station_numbers=numbers,
        station_names=names,
        edges=edges,
        total_distance_m=total,
        transfer_count=len(transfer_stations),
        involved_lines=involved_lines,
        transfer_stations=transfer_stations,
        mode=config.mode,
    )
