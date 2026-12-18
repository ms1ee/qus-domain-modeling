"""Shortest-path computation over the subway graph.

The algorithm is Dijkstra's algorithm driven by a binary-heap priority queue
(``MinPQ``), giving O((V + E) log V) behaviour.

Search states are ``(station_number, arrival_line)`` pairs so that line
changes (transfers) can be counted exactly and limited by ``max_transfers``.
The priority key depends on the query mode:

* ``shortest_distance``: minimise total distance.
* ``least_transfer``: minimise transfers first, then distance.
* ``comprehensive``: minimise distance plus a penalty per transfer.

``preferred_lines`` adds a penalty to edges that are not on a preferred line.
Reported distances are always the real travelled distances in meters.
"""

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance (meters) added for each transfer in comprehensive mode.
TRANSFER_PENALTY_M = 300.0
# Penalty (meters) added for each edge outside the preferred lines.
PREFERENCE_PENALTY_M = 500.0

INFINITY = float("inf")


def normalize_lines(lines):
    """Normalize a line preference into a list of line names.

    Accepts None, a single line name (string), or an iterable of line names.
    """
    if lines is None:
        return []
    if isinstance(lines, str):
        text = lines.strip()
        return [text] if text else []
    result = []
    for line in lines:
        if line is None:
            continue
        text = str(line).strip()
        if text and text not in result:
            result.append(text)
    return result


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode {mode!r}; expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = normalize_lines(preferred_lines)


class MinPQ:
    """Binary min-heap priority queue.

    Items are stored with comparable keys; ``del_min`` returns the item with
    the smallest key.
    """

    def __init__(self):
        self._keys = []
        self._items = []

    def __len__(self):
        return len(self._keys)

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._keys

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._keys:
            raise IndexError("priority queue is empty")
        return self._keys[0]

    def insert(self, key, item):
        """Insert ``item`` with priority ``key``."""
        self._keys.append(key)
        self._items.append(item)
        self._sift_up(len(self._keys) - 1)

    def del_min(self):
        """Remove and return the ``(key, item)`` pair with the smallest key."""
        if not self._keys:
            raise IndexError("priority queue is empty")
        min_key, min_item = self._keys[0], self._items[0]
        last_key = self._keys.pop()
        last_item = self._items.pop()
        if self._keys:
            self._keys[0] = last_key
            self._items[0] = last_item
            self._sift_down(0)
        return min_key, min_item

    def _swap(self, i, j):
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._items[i], self._items[j] = self._items[j], self._items[i]

    def _sift_up(self, k):
        while k > 0:
            parent = (k - 1) // 2
            if self._keys[k] < self._keys[parent]:
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sift_down(self, k):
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


class ShortestPath:
    """Dijkstra-based shortest path computation from a single source station.

    Attributes:
        source: Source station number.
        config: The ``PathfindingConfig`` in use.
        dist_to: Mapping of every station number in the graph to the real
            travelled distance (meters) of its best path. Unreachable stations
            map to ``float('inf')``.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"source station {source!r} is not in the graph")
        self._graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        # state -> (distance_m, transfers, penalty, previous_state, edge)
        self._info = {}
        # station number -> best state reaching that station
        self._node_state = {}
        self._run()

    def _cost_key(self, distance, transfers, penalty):
        """Build the comparable priority key for a search state."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, distance + penalty)
        if mode == MODE_COMPREHENSIVE:
            return (distance + penalty + TRANSFER_PENALTY_M * transfers,)
        return (distance + penalty,)

    def _run(self):
        max_transfers = self.config.max_transfers
        preferred = set(normalize_lines(self.config.preferred_lines))

        start_state = (self.source, None)
        start_key = self._cost_key(0.0, 0, 0.0)
        best_key = {start_state: start_key}
        self._info[start_state] = (0.0, 0, 0.0, None, None)

        pq = MinPQ()
        pq.insert(start_key, start_state)
        settled_order = []
        settled = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            settled_order.append(state)

            node, line = state
            distance, transfers, penalty, _, _ = self._info[state]

            for edge in self._graph.adjacent(node):
                nxt = edge.other(node)
                new_transfers = transfers
                if line is not None and edge.line != line:
                    new_transfers += 1
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                new_penalty = penalty
                if preferred and edge.line not in preferred:
                    new_penalty += PREFERENCE_PENALTY_M
                new_distance = distance + edge.distance
                new_state = (nxt, edge.line)
                if new_state in settled:
                    continue
                new_key = self._cost_key(new_distance, new_transfers, new_penalty)
                old_key = best_key.get(new_state)
                if old_key is None or new_key < old_key:
                    best_key[new_state] = new_key
                    self._info[new_state] = (
                        new_distance, new_transfers, new_penalty, state, edge
                    )
                    pq.insert(new_key, new_state)

        # Settled states are visited in increasing key order, so the first
        # state settled for a station is that station's best label.
        for state in settled_order:
            node = state[0]
            if node not in self._node_state:
                self._node_state[node] = state

        # Every vertex gets an entry; unreachable vertices stay at infinity.
        for node in self._graph.vertices():
            if node in self._node_state:
                self.dist_to[node] = self._info[self._node_state[node]][0]
            else:
                self.dist_to[node] = INFINITY

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the current constraints."""
        return target in self._node_state

    def path_with_edges(self, target):
        """Return the station sequence and edge sequence from source to target.

        Returns:
            tuple: ``(list of station numbers, list of Edge)``. Both lists are
            empty if the target is unreachable.
        """
        if target not in self._node_state:
            return [], []
        state = self._node_state[target]
        nodes = [target]
        edges = []
        while True:
            _, _, _, prev_state, edge = self._info[state]
            if prev_state is None:
                break
            edges.append(edge)
            nodes.append(prev_state[0])
            state = prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line transfers on the path to ``target``.

        Returns:
            int: Transfer count. Unreachable targets report 0, consistent
            with the empty path returned by ``path_with_edges``.
        """
        if target not in self._node_state:
            return 0
        return self._info[self._node_state[target]][1]
