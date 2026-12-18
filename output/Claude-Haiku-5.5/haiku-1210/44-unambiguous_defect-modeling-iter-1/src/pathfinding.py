"""Shortest-path computation based on Dijkstra's algorithm.

The search runs over states (station, arrival line). This makes transfers
explicit: changing from one line to another at a station counts as one
transfer. Costs are compared lexicographically according to the search mode:

- shortest_distance: distance, then transfers, then non-preferred segments
- least_transfer:    transfers, then distance, then non-preferred segments
- comprehensive:     distance plus weighted penalties for transfers and
                     non-preferred segments, then transfers, then distance

Each extension only adds non-negative amounts, so the label-setting property
of Dijkstra's algorithm holds for all modes.
"""

import math

MODES = ("shortest_distance", "least_transfer", "comprehensive")

# Penalties (expressed in meters) used by the comprehensive mode.
TRANSFER_PENALTY_M = 500.0
PREFERENCE_PENALTY_M = 300.0


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of MODES.
        max_transfers: maximum number of transfers allowed, or None for no limit.
        preferred_lines: list of official line names the passenger prefers.
    """

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        if mode not in MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {', '.join(MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []


class MinPQ:
    """Indexed binary min-heap priority queue.

    Items are unique hashable objects; each carries a comparable key. Supports
    insert, delete-min and decrease-key in O(log n), which gives Dijkstra's
    algorithm its O((V+E) log V) running time.
    """

    def __init__(self):
        self._items = []
        self._keys = []
        self._pos = {}

    @property
    def size(self):
        """Number of items in the queue."""
        return len(self._items)

    def __len__(self):
        return len(self._items)

    def is_empty(self):
        """Return True if the queue has no items."""
        return not self._items

    def contains(self, item):
        """Return True if the item is currently in the queue."""
        return item in self._pos

    def insert(self, item, key):
        """Insert an item with the given key."""
        if item in self._pos:
            raise ValueError("Item already in the priority queue")
        self._items.append(item)
        self._keys.append(key)
        index = len(self._items) - 1
        self._pos[item] = index
        self._swim(index)

    def min_item(self):
        """Return the item with the smallest key without removing it."""
        if not self._items:
            raise IndexError("Priority queue is empty")
        return self._items[0]

    def min_key(self):
        """Return the smallest key in the queue."""
        if not self._keys:
            raise IndexError("Priority queue is empty")
        return self._keys[0]

    def decrease_key(self, item, key):
        """Lower the key of an item already in the queue."""
        index = self._pos[item]
        if key > self._keys[index]:
            raise ValueError("New key is larger than the current key")
        self._keys[index] = key
        self._swim(index)

    def del_min(self):
        """Remove and return the item with the smallest key."""
        if not self._items:
            raise IndexError("Priority queue is empty")
        item = self._items[0]
        last = len(self._items) - 1
        self._swap(0, last)
        self._items.pop()
        self._keys.pop()
        del self._pos[item]
        if self._items:
            self._sink(0)
        return item

    def _swap(self, i, j):
        self._items[i], self._items[j] = self._items[j], self._items[i]
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._pos[self._items[i]] = i
        self._pos[self._items[j]] = j

    def _swim(self, k):
        while k > 0:
            parent = (k - 1) // 2
            if self._keys[k] < self._keys[parent]:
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
            if child + 1 < n and self._keys[child + 1] < self._keys[child]:
                child += 1
            if self._keys[child] < self._keys[k]:
                self._swap(k, child)
                k = child
            else:
                break


class ShortestPath:
    """Dijkstra-based path finder over a subway Graph.

    Attributes:
        dist_to: dict mapping station number to the distance (meters) of the
                 route selected for that station.
    """

    def __init__(self, graph, source, config=None):
        if source not in graph:
            raise ValueError(f"Source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._labels = {}   # state -> (distance, transfers, off_preference_segments)
        self._best = {}     # station number -> best settled state
        self._parent = {}   # state -> (previous state, edge)
        self._run()

    def _key(self, label):
        """Return the comparison key of a label according to the search mode."""
        dist, transfers, off = label
        mode = self.config.mode
        if mode == "least_transfer":
            return (transfers, dist, off)
        if mode == "comprehensive":
            cost = dist + TRANSFER_PENALTY_M * transfers + PREFERENCE_PENALTY_M * off
            return (cost, transfers, dist)
        return (dist, transfers, off)

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line) states."""
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)
        start = (self.source, None)
        self._labels[start] = (0.0, 0, 0)

        pq = MinPQ()
        pq.insert(start, self._key(self._labels[start]))
        settled = set()

        while not pq.is_empty():
            state = pq.del_min()
            settled.add(state)
            node, line = state
            dist, transfers, off = self._labels[state]
            if node not in self._best:
                self._best[node] = state

            for edge in self.graph.neighbors(node):
                next_line = edge.line
                transfer = 1 if (line is not None and next_line != line) else 0
                new_transfers = transfers + transfer
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                new_off = off + (1 if preferred and next_line not in preferred else 0)
                new_label = (dist + edge.distance, new_transfers, new_off)
                next_state = (edge.dest, next_line)
                if next_state in settled:
                    continue
                new_key = self._key(new_label)
                if next_state not in self._labels or new_key < self._key(self._labels[next_state]):
                    self._labels[next_state] = new_label
                    self._parent[next_state] = (state, edge)
                    if pq.contains(next_state):
                        pq.decrease_key(next_state, new_key)
                    else:
                        pq.insert(next_state, new_key)

        for node, state in self._best.items():
            self.dist_to[node] = self._labels[state][0]

    def has_path_to(self, target):
        """Return True if the target station is reachable under the configuration."""
        return target in self._best

    def get_distance(self, target):
        """Return the distance of the selected route, or math.inf if unreachable."""
        if target not in self._best:
            return math.inf
        return self._labels[self._best[target]][0]

    def get_transfer_count(self, target):
        """Return the number of transfers on the selected route (0 if unreachable)."""
        if target not in self._best:
            return 0
        return self._labels[self._best[target]][1]

    def path_with_edges(self, target):
        """Return the route to the target as (station numbers, edges).

        The station list starts with the source and ends with the target. The
        edge list holds the Edge object used for each step, in travel order.
        Returns ([], []) if the target is unreachable.
        """
        if target not in self._best:
            return [], []
        state = self._best[target]
        edges = []
        while state in self._parent:
            previous, edge = self._parent[state]
            edges.append(edge)
            state = previous
        edges.reverse()
        stations = [self.source] + [edge.dest for edge in edges]
        return stations, edges
