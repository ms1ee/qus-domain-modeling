"""Shortest-path computation for the subway network.

Contains:
    MinPQ            - indexed binary min-heap used as Dijkstra's priority queue.
    PathfindingConfig- query configuration (mode, transfer limit, line preference).
    ShortestPath     - Dijkstra's algorithm with path backtracking.
"""

from models import Edge  # noqa: F401  (documented type of path edges)


class MinPQ:
    """Indexed binary min-heap supporting insert, decrease-key and delete-min.

    All operations are O(log n); this gives Dijkstra's algorithm its
    O((V + E) log V) running time.
    """

    def __init__(self):
        self._heap = []   # heap-ordered list of items
        self._pos = {}    # item -> index in heap
        self._key = {}    # item -> priority key

    def __len__(self):
        return len(self._heap)

    def size(self):
        """Return the number of items in the queue."""
        return len(self._heap)

    def is_empty(self):
        """Return True if the queue has no items."""
        return not self._heap

    def contains(self, item):
        """Return True if ``item`` is currently in the queue."""
        return item in self._pos

    def insert(self, item, key):
        """Insert ``item`` with priority ``key``."""
        if item in self._pos:
            raise ValueError(f"Item {item!r} is already in the queue")
        self._heap.append(item)
        self._pos[item] = len(self._heap) - 1
        self._key[item] = key
        self._swim(len(self._heap) - 1)

    def decrease_key(self, item, key):
        """Lower the priority of an item already in the queue."""
        if item not in self._pos:
            raise KeyError(f"Item {item!r} is not in the queue")
        if key > self._key[item]:
            raise ValueError("New key must not be larger than the current key")
        self._key[item] = key
        self._swim(self._pos[item])

    def min_item(self):
        """Return the item with the smallest key without removing it."""
        if not self._heap:
            raise IndexError("Priority queue is empty")
        return self._heap[0]

    def min_key(self):
        """Return the smallest key in the queue."""
        if not self._heap:
            raise IndexError("Priority queue is empty")
        return self._key[self._heap[0]]

    def del_min(self):
        """Remove and return the item with the smallest key."""
        if not self._heap:
            raise IndexError("Priority queue is empty")
        last = len(self._heap) - 1
        self._swap(0, last)
        top = self._heap.pop()
        del self._pos[top]
        del self._key[top]
        if self._heap:
            self._sink(0)
        return top

    # ----- heap helpers ---------------------------------------------------
    def _key_at(self, index):
        return self._key[self._heap[index]]

    def _swap(self, i, j):
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]
        self._pos[self._heap[i]] = i
        self._pos[self._heap[j]] = j

    def _swim(self, k):
        while k > 0:
            parent = (k - 1) // 2
            if self._key_at(parent) <= self._key_at(k):
                break
            self._swap(parent, k)
            k = parent

    def _sink(self, k):
        n = len(self._heap)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._key_at(child + 1) < self._key_at(child):
                child += 1
            if self._key_at(k) <= self._key_at(child):
                break
            self._swap(k, child)
            k = child


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of MODES.
            - "shortest_distance": minimise total distance.
            - "least_transfer": minimise transfers first, then distance.
            - "comprehensive": distance plus a penalty per transfer.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: Line names preferred by the passenger. Edges on other
            lines receive a soft penalty when this list is non-empty.
    """

    MODES = ("shortest_distance", "least_transfer", "comprehensive")

    # Cost terms (in meters-equivalent units).
    TRANSFER_PENALTY_M = 1000.0          # comprehensive mode: cost of one transfer
    LEAST_TRANSFER_WEIGHT = 1.0e9        # least_transfer mode: dominates distance
    LINE_PREFERENCE_PENALTY_M = 500.0    # cost of riding a non-preferred line

    def __init__(self, mode="comprehensive", max_transfers=None, preferred_lines=None):
        if mode not in self.MODES:
            raise ValueError(f"Unknown mode {mode!r}; expected one of {self.MODES}")
        if max_transfers is not None:
            if not isinstance(max_transfers, int) or isinstance(max_transfers, bool):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class ShortestPath:
    """Dijkstra's shortest path from a single source station.

    The search is label-setting over stations. Each station keeps the label
    (cost, distance, transfer count, arriving line) of its best path under the
    configured mode. Transfers are counted whenever consecutive edges belong
    to different lines.

    Attributes:
        dist_to: dict station number -> total distance (meters) of the chosen path.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Source station {source!r} is not in the graph")
        self._graph = graph
        self.source = source
        self.config = config or PathfindingConfig()

        self.dist_to = {}       # station -> distance in meters
        self._cost = {}         # station -> cost used for ordering
        self._transfers = {}    # station -> number of transfers on best path
        self._line_at = {}      # station -> line of the edge that reached it
        self._edge_to = {}      # station -> Edge used to reach it

        self._run()

    def _step_cost(self, edge, transfer):
        """Cost of traversing ``edge`` under the configured mode."""
        cfg = self.config
        cost = edge.weight
        if cfg.mode == "least_transfer":
            cost += transfer * PathfindingConfig.LEAST_TRANSFER_WEIGHT
        elif cfg.mode == "comprehensive":
            cost += transfer * PathfindingConfig.TRANSFER_PENALTY_M
        if cfg.preferred_lines and edge.line not in cfg.preferred_lines:
            cost += PathfindingConfig.LINE_PREFERENCE_PENALTY_M
        return cost

    def _run(self):
        cfg = self.config
        s = self.source
        self._cost[s] = 0.0
        self.dist_to[s] = 0
        self._transfers[s] = 0
        self._line_at[s] = None

        pq = MinPQ()
        pq.insert(s, 0.0)
        done = set()

        while not pq.is_empty():
            v = pq.del_min()
            done.add(v)
            for edge in self._graph.adj(v):
                w = edge.other(v)
                if w in done:
                    continue

                prev_line = self._line_at[v]
                transfer = 1 if (prev_line is not None and edge.line != prev_line) else 0
                new_transfers = self._transfers[v] + transfer
                if cfg.max_transfers is not None and new_transfers > cfg.max_transfers:
                    continue

                new_cost = self._cost[v] + self._step_cost(edge, transfer)
                if w not in self._cost or new_cost < self._cost[w]:
                    self._cost[w] = new_cost
                    self.dist_to[w] = self.dist_to[v] + edge.distance
                    self._transfers[w] = new_transfers
                    self._line_at[w] = edge.line
                    self._edge_to[w] = edge
                    if pq.contains(w):
                        pq.decrease_key(w, new_cost)
                    else:
                        pq.insert(w, new_cost)

    # ----- public API -----------------------------------------------------
    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the current constraints."""
        return target in self._cost

    def distance_to(self, target):
        """Return the distance in meters to ``target`` (raises if unreachable)."""
        if target not in self.dist_to:
            raise KeyError(f"No path to station {target!r}")
        return self.dist_to[target]

    def get_transfer_count(self, target):
        """Return the number of line transfers on the path to ``target``."""
        return self._transfers.get(target, 0)

    def path_with_edges(self, target):
        """Backtrack the shortest path to ``target``.

        Returns:
            tuple: (list of station numbers from source to target,
                    list of Edge objects traversed in the same order).
            If the target is unreachable, returns ([], []).
        """
        if target not in self._cost:
            return [], []
        nodes = [target]
        edges = []
        v = target
        while v != self.source:
            edge = self._edge_to[v]
            edges.append(edge)
            v = edge.other(v)
            nodes.append(v)
        nodes.reverse()
        edges.reverse()
        return nodes, edges
