"""Shortest-path computation on the subway graph.

The module provides:

* ``MinPQ``: a binary min-heap used as the priority queue of Dijkstra's
  algorithm (O(log V) insert and delete-min).
* ``PathfindingConfig``: query settings (mode, transfer limit, preferred lines).
* ``ShortestPath``: Dijkstra's algorithm over states ``(station, line, transfers)``
  so that line changes (transfers) at multi-line interchange stations are
  modelled correctly.

Supported modes:

* ``shortest_distance``: minimise the total travelled distance.
* ``least_transfer``: minimise the number of transfers, then the distance.
* ``comprehensive``: minimise distance plus a penalty per transfer.

Passing a ``preferred_lines`` list adds a penalty to every segment that is not
operated by one of the preferred lines, so those lines are favoured when the
alternatives are comparable.
"""

# Penalty (in meters of equivalent cost) added for every transfer in comprehensive mode.
TRANSFER_PENALTY_M = 1000.0

# Penalty (in meters of equivalent cost) added for every segment on a non-preferred line.
PREFERRED_LINE_PENALTY_M = 300.0

# Safety cap on transfers used when no --max_transfers limit is configured.
DEFAULT_TRANSFER_CAP = 10

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)


class PathfindingConfig:
    """Settings that control a path query.

    Attributes:
        mode: One of ``MODES``.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: List of line names that are favoured.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in MODES:
            raise ValueError(f"Unknown query mode '{mode}'. Choose from {', '.join(MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class MinPQ:
    """Binary min-heap priority queue.

    Items are (key, value) pairs ordered by key. Keys must support ``<``.
    """

    def __init__(self):
        self._keys = []
        self._values = []

    def size(self) -> int:
        """Return the number of items in the queue."""
        return len(self._keys)

    def __len__(self):
        return len(self._keys)

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._keys

    def min_key(self):
        """Return the smallest key without removing it.

        Raises:
            IndexError: If the queue is empty.
        """
        if self.is_empty():
            raise IndexError("min_key() called on an empty MinPQ")
        return self._keys[0]

    def insert(self, key, value):
        """Insert a (key, value) pair in O(log n)."""
        self._keys.append(key)
        self._values.append(value)
        self._swim(len(self._keys) - 1)

    def del_min(self):
        """Remove and return the (key, value) pair with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        if self.is_empty():
            raise IndexError("del_min() called on an empty MinPQ")
        min_key, min_value = self._keys[0], self._values[0]
        last = len(self._keys) - 1
        self._swap(0, last)
        self._keys.pop()
        self._values.pop()
        if self._keys:
            self._sink(0)
        return min_key, min_value

    def _less(self, i, j):
        return self._keys[i] < self._keys[j]

    def _swap(self, i, j):
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._values[i], self._values[j] = self._values[j], self._values[i]

    def _swim(self, k):
        """Move the item at index k up until the heap property holds."""
        while k > 0:
            parent = (k - 1) // 2
            if not self._less(k, parent):
                break
            self._swap(k, parent)
            k = parent

    def _sink(self, k):
        """Move the item at index k down until the heap property holds."""
        n = len(self._keys)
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


class ShortestPath:
    """Dijkstra-based shortest path search from a source station.

    The search runs over states ``(station, line_used_to_arrive, transfers)``.
    This allows transfers at interchange stations to be counted and limited.

    Attributes:
        graph: The Graph being searched.
        source: Station number of the origin.
        config: The PathfindingConfig in effect.
        dist_to: dict mapping station number -> actual travelled distance (meters)
            along the chosen best path to that station.
    """

    def __init__(self, graph, source, config=None):
        if source not in graph.adjacency_list:
            raise ValueError(f"Source station {source} is not part of the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self._states = []
        self._best_state = {}
        self._compute()

    def _edge_penalty(self, line):
        """Return the preference penalty for travelling on ``line``."""
        preferred = self.config.preferred_lines
        if not preferred or line in preferred:
            return 0.0
        return PREFERRED_LINE_PENALTY_M

    def _priority(self, cost, transfers):
        """Build the mode-specific priority tuple (smaller is better)."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, cost)
        if mode == MODE_COMPREHENSIVE:
            return (cost + TRANSFER_PENALTY_M * transfers,)
        return (cost,)

    def _make_state(self, node, line, transfers, dist, cost, prev, edge):
        return {
            "node": node,
            "line": line,
            "transfers": transfers,
            "dist": dist,
            "cost": cost,
            "prio": self._priority(cost, transfers),
            "prev": prev,
            "edge": edge,
        }

    def _compute(self):
        """Run Dijkstra's algorithm over the state space."""
        if self.config.max_transfers is not None:
            cap = self.config.max_transfers
        else:
            cap = DEFAULT_TRANSFER_CAP

        states = self._states
        states.append(self._make_state(self.source, None, 0, 0.0, 0.0, None, None))

        # Live label for each (node, line, transfers) key -> state index.
        best = {(self.source, None, 0): 0}
        pq = MinPQ()
        pq.insert(states[0]["prio"], 0)

        while not pq.is_empty():
            _prio, sid = pq.del_min()
            st = states[sid]
            node, line_in, transfers = st["node"], st["line"], st["transfers"]
            if best.get((node, line_in, transfers)) != sid:
                continue  # superseded by a better label

            for edge in self.graph.adj(node):
                nxt = edge.other(node)
                t2 = transfers + (1 if line_in is not None and edge.line != line_in else 0)
                if t2 > cap:
                    continue
                dist2 = st["dist"] + edge.distance
                cost2 = st["cost"] + edge.distance + self._edge_penalty(edge.line)
                prio2 = self._priority(cost2, t2)
                key = (nxt, edge.line, t2)
                live = best.get(key)
                if live is not None and states[live]["prio"] <= prio2:
                    continue
                new_id = len(states)
                states.append({
                    "node": nxt,
                    "line": edge.line,
                    "transfers": t2,
                    "dist": dist2,
                    "cost": cost2,
                    "prio": prio2,
                    "prev": sid,
                    "edge": edge,
                })
                best[key] = new_id
                pq.insert(prio2, new_id)

        # Choose the best live state for every reachable station.
        for (node, _line, _t), sid in best.items():
            current = self._best_state.get(node)
            if current is None or states[sid]["prio"] < states[current]["prio"]:
                self._best_state[node] = sid
        for node, sid in self._best_state.items():
            self.dist_to[node] = states[sid]["dist"]

    def has_path_to(self, target) -> bool:
        """Return True if ``target`` is reachable from the source."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the station sequence and edges of the best path to ``target``.

        Returns:
            (nodes, edges) where nodes is a list of station numbers from the
            source to the target and edges is the list of traversed Edge objects.
            Both lists are empty if the target is unreachable.
        """
        sid = self._best_state.get(target)
        if sid is None:
            return [], []
        nodes = []
        edges = []
        while sid is not None:
            st = self._states[sid]
            nodes.append(st["node"])
            if st["edge"] is not None:
                edges.append(st["edge"])
            sid = st["prev"]
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target) -> int:
        """Return the number of transfers on the best path to ``target``.

        Raises:
            ValueError: If the target is unreachable.
        """
        sid = self._best_state.get(target)
        if sid is None:
            raise ValueError(f"Station {target} is unreachable from the source")
        return self._states[sid]["transfers"]
