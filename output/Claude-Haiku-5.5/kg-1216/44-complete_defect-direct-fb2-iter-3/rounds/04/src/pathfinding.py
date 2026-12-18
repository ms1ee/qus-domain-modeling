"""Shortest-path computation on the subway graph.

Implements a binary-heap priority queue (MinPQ) and a Dijkstra-based
ShortestPath search. The search is performed over labels of the form
(station, line-of-arrival) so that line changes (transfers) can be counted
and constrained. Costs are tuples whose components are non-negative and
additive, which keeps Dijkstra's algorithm correct for lexicographic keys.
"""

import itertools

from errors import NoPathError

# Comprehensive mode: each transfer is considered equivalent to this many meters.
TRANSFER_PENALTY_M = 1000

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: List of preferred line names. Edges on other lines are
            penalised as a tie-breaker. An empty list means no preference.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode {mode!r}; expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = [str(line).strip() for line in (preferred_lines or []) if str(line).strip()]

    def is_preferred_line(self, line):
        """Return True if ``line`` is acceptable under the line preference."""
        return not self.preferred_lines or line in self.preferred_lines


class MinPQ:
    """Min-priority queue implemented as a binary heap.

    Entries are (key, sequence, item) triples; the sequence number makes
    ordering total so that items themselves are never compared.
    """

    def __init__(self):
        self._heap = []
        self._seq = itertools.count()

    def __len__(self):
        return len(self._heap)

    def is_empty(self):
        """Return True if the queue holds no entries."""
        return not self._heap

    def insert(self, key, item):
        """Insert ``item`` with priority ``key``. O(log n)."""
        self._heap.append((key, next(self._seq), item))
        self._swim(len(self._heap) - 1)

    def min(self):
        """Return (key, item) with the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, item = self._heap[0]
        return key, item

    def del_min(self):
        """Remove and return (key, item) with the smallest key. O(log n)."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sink(0)
        return top[0], top[2]

    def _less(self, i, j):
        return self._heap[i][:2] < self._heap[j][:2]

    def _swap(self, i, j):
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]

    def _swim(self, k):
        while k > 0:
            parent = (k - 1) // 2
            if self._less(k, parent):
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sink(self, k):
        n = len(self._heap)
        while True:
            left = 2 * k + 1
            if left >= n:
                break
            child = left
            right = left + 1
            if right < n and self._less(right, left):
                child = right
            if self._less(child, k):
                self._swap(child, k)
                k = child
            else:
                break


class _Label:
    """Best known label for a search state (station, arriving line)."""

    __slots__ = ("key", "transfers", "distance", "nonpref", "parent", "edge")

    def __init__(self, key, transfers, distance, nonpref, parent, edge):
        self.key = key
        self.transfers = transfers
        self.distance = distance
        self.nonpref = nonpref
        self.parent = parent
        self.edge = edge


class ShortestPath:
    """Dijkstra-based optimal path search from a source station.

    Args:
        graph: The Graph to search.
        source: Station number of the starting station.
        config: PathfindingConfig; defaults to shortest-distance mode.

    Attributes:
        dist_to: dict mapping station number -> total distance in meters of the
            selected best path to that station (only reachable stations).
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self._mode = self.config.mode
        self._labels = {}
        self._best_state = {}
        self.dist_to = {}
        self._run()

    def _cost(self, transfers, distance, nonpref):
        """Build the lexicographic cost key for the accumulated totals."""
        if self._mode == MODE_LEAST_TRANSFER:
            return (transfers, distance, nonpref)
        if self._mode == MODE_COMPREHENSIVE:
            return (distance + transfers * TRANSFER_PENALTY_M, nonpref, distance)
        return (distance, nonpref)

    def _run(self):
        max_transfers = self.config.max_transfers
        start_state = (self.source, None)
        start_key = self._cost(0, 0, 0)
        self._labels[start_state] = _Label(start_key, 0, 0, 0, None, None)

        pq = MinPQ()
        pq.insert(start_key, start_state)

        while not pq.is_empty():
            key, state = pq.del_min()
            label = self._labels[state]
            if key != label.key:
                continue  # stale queue entry
            node, line = state
            for edge in self.graph.adj(node):
                nxt = edge.other(node)
                transfers = label.transfers
                if line is not None and line != edge.line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue
                distance = label.distance + edge.weight
                nonpref = label.nonpref + (0 if self.config.is_preferred_line(edge.line) else 1)
                new_key = self._cost(transfers, distance, nonpref)
                next_state = (nxt, edge.line)
                old = self._labels.get(next_state)
                if old is None or new_key < old.key:
                    self._labels[next_state] = _Label(new_key, transfers, distance, nonpref, state, edge)
                    pq.insert(new_key, next_state)

        # Select the best label per station.
        for state, label in self._labels.items():
            node = state[0]
            current = self._best_state.get(node)
            if current is None or label.key < self._labels[current].key:
                self._best_state[node] = state
        for node, state in self._best_state.items():
            self.dist_to[node] = self._labels[state].distance

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the current configuration."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the station sequence and edge sequence from source to target.

        Returns:
            (list[int], list[Edge]): station numbers from source to target, and
            the edges traversed between consecutive stations.

        Raises:
            NoPathError: If the target cannot be reached under the constraints.
        """
        if target not in self._best_state:
            raise NoPathError(f"no path found to station {target}")
        state = self._best_state[target]
        label = self._labels[state]
        edges = []
        while label.parent is not None:
            edges.append(label.edge)
            state = label.parent
            label = self._labels[state]
        edges.reverse()

        nodes = [self.source]
        current = self.source
        for edge in edges:
            current = edge.other(current)
            nodes.append(current)
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the selected path to ``target``.

        Raises:
            NoPathError: If the target cannot be reached.
        """
        if target not in self._best_state:
            raise NoPathError(f"no path found to station {target}")
        return self._labels[self._best_state[target]].transfers
