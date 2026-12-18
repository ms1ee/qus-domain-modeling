"""Shortest path computation for the Beijing Subway graph.

Implements Dijkstra's algorithm with a binary-heap priority queue (MinPQ).
The search runs over states (station, line of last ride, transfers used) so
that transfer limits and line preferences can be honoured exactly.
"""

from __future__ import annotations

import heapq

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Extra cost (in meters-equivalent) for riding a line that is not preferred.
PREFERENCE_PENALTY_M = 1000.0
# Extra cost (in meters-equivalent) per transfer in comprehensive mode.
COMPREHENSIVE_TRANSFER_PENALTY_M = 1000.0
# Dominant cost per transfer in least_transfer mode (larger than any route distance).
LEAST_TRANSFER_WEIGHT = 1e9
# Transfer cap used when no maximum is configured (keeps the search finite).
DEFAULT_TRANSFER_CAP = 10


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum number of allowed transfers, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(
                f"Unsupported mode '{mode}', expected one of: {', '.join(VALID_MODES)}"
            )
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        if preferred_lines is None:
            preferred = []
        elif isinstance(preferred_lines, str):
            preferred = [preferred_lines]
        else:
            preferred = list(preferred_lines)
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = preferred

    def transfer_cap(self):
        """Return the maximum number of transfers explored by the search."""
        if self.max_transfers is None:
            return DEFAULT_TRANSFER_CAP
        return self.max_transfers

    def transfer_weight(self):
        """Return the extra cost added for each transfer, depending on the mode."""
        if self.mode == MODE_LEAST_TRANSFER:
            return LEAST_TRANSFER_WEIGHT
        if self.mode == MODE_COMPREHENSIVE:
            return COMPREHENSIVE_TRANSFER_PENALTY_M
        return 0.0


class MinPQ:
    """Min priority queue backed by a binary heap.

    Entries are (priority, item) tuples stored in ``heap``. Insertion and
    removal take O(log n) time.

    Attributes:
        heap: list of (priority, item) tuples forming a binary heap.
        size: number of entries currently stored.
    """

    def __init__(self):
        self.heap = []
        self.size = 0

    def insert(self, priority, item):
        """Insert an item with the given priority."""
        heapq.heappush(self.heap, (priority, item))
        self.size += 1

    def del_min(self):
        """Remove and return the (priority, item) pair with the smallest priority."""
        if not self.heap:
            raise IndexError("priority queue is empty")
        priority, item = heapq.heappop(self.heap)
        self.size -= 1
        return priority, item

    def min(self):
        """Return the smallest (priority, item) pair without removing it."""
        if not self.heap:
            raise IndexError("priority queue is empty")
        return self.heap[0]

    def is_empty(self):
        """Return True if the queue has no entries."""
        return self.size == 0

    def __len__(self):
        return self.size


class _SearchState:
    """A labelled search state produced by the Dijkstra search."""

    __slots__ = ("node", "line", "transfers", "cost", "distance", "prev_key", "edge")

    def __init__(self, node, line, transfers, cost, distance, prev_key, edge):
        self.node = node
        self.line = line
        self.transfers = transfers
        self.cost = cost
        self.distance = distance
        self.prev_key = prev_key
        self.edge = edge


class ShortestPath:
    """Dijkstra-based shortest path computation from one source station.

    The search is run immediately on construction.

    Attributes:
        source: Source station number.
        config: PathfindingConfig in use.
        dist_to: dict mapping station number -> real travelled distance (meters)
            of the best path found to that station.
        cost_to: dict mapping station number -> search cost of that path
            (distance plus mode-dependent penalties).
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self.cost_to = {}
        self._states = {}
        self._node_keys = {}
        self._run()

    @staticmethod
    def _make_key(node, line, transfers):
        """Build the string key identifying a search state."""
        return f"{node}|{transfers}|{line if line is not None else ''}"

    def _run(self):
        """Execute Dijkstra's algorithm over the (station, line, transfers) state space."""
        config = self.config
        cap = config.transfer_cap()
        transfer_weight = config.transfer_weight()
        preferred = set(config.preferred_lines)

        start_key = self._make_key(self.source, None, 0)
        self._states[start_key] = _SearchState(self.source, None, 0, 0.0, 0.0, None, None)

        queue = MinPQ()
        queue.insert(0.0, start_key)
        settled = set()

        while not queue.is_empty():
            cost, key = queue.del_min()
            if key in settled:
                continue
            state = self._states[key]
            if cost > state.cost:
                # Stale queue entry; a cheaper label was found later.
                continue
            settled.add(key)

            # The first settled label of a station is its cheapest one.
            if state.node not in self._node_keys:
                self._node_keys[state.node] = key
                self.dist_to[state.node] = state.distance
                self.cost_to[state.node] = state.cost

            for edge in self.graph.neighbors(state.node):
                changed = state.line is not None and edge.line != state.line
                transfers = state.transfers + (1 if changed else 0)
                if transfers > cap:
                    continue

                step = edge.distance
                if preferred and edge.line not in preferred:
                    step += PREFERENCE_PENALTY_M
                if changed:
                    step += transfer_weight
                new_cost = state.cost + step

                new_key = self._make_key(edge.dest, edge.line, transfers)
                if new_key in settled:
                    continue
                existing = self._states.get(new_key)
                if existing is None or new_cost < existing.cost:
                    self._states[new_key] = _SearchState(
                        edge.dest,
                        edge.line,
                        transfers,
                        new_cost,
                        state.distance + edge.distance,
                        key,
                        edge,
                    )
                    queue.insert(new_cost, new_key)

    def has_path(self, target):
        """Return True if the target station can be reached under the configuration."""
        return target in self._node_keys

    def path_with_edges(self, target):
        """Reconstruct the shortest path from the source to the target.

        Returns:
            tuple: (list of station numbers from source to target,
                    list of Edge objects traversed in order).
            If the target is unreachable, returns ([], []).
        """
        if target not in self._node_keys:
            return [], []
        nodes = []
        edges = []
        key = self._node_keys[target]
        while key is not None:
            state = self._states[key]
            nodes.append(state.node)
            if state.edge is not None:
                edges.append(state.edge)
            key = state.prev_key
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes along the path to the target.

        Returns 0 if the target is unreachable.
        """
        if target not in self._node_keys:
            return 0
        _, edges = self.path_with_edges(target)
        return sum(1 for prev, nxt in zip(edges, edges[1:]) if prev.line != nxt.line)
