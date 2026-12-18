"""Shortest path computation with Dijkstra's algorithm and a binary-heap priority queue.

The search runs over states (station number, incoming line). This allows the
number of line transfers to be tracked exactly, which is required by the
least_transfer and comprehensive modes and by the max_transfers limit.

Since every state key is an additive, non-negative cost, the first settled
state of a station is its optimal label, so the search can stop labelling
stations correctly while still expanding all states.
"""

import heapq

from models import Graph  # noqa: F401  (documented dependency)

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Cost of one line transfer, in meters, used by the comprehensive mode.
TRANSFER_PENALTY_M = 500.0
# Extra cost per edge on a non-preferred line, used by the comprehensive mode.
PREFERENCE_PENALTY_M = 300.0
# Tiny tie-breaking cost per edge on a non-preferred line, used by other modes.
TIEBREAK_PENALTY_M = 0.001
# Lexicographic weight of a transfer in the least_transfer mode (larger than any route length).
LEAST_TRANSFER_WEIGHT_M = 1e9


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum allowed number of transfers, or None for no limit.
        preferred_lines: list of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []
        self.validate()

    def validate(self):
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in VALID_MODES:
            raise ValueError(
                f"Unsupported mode '{self.mode}', expected one of: {', '.join(VALID_MODES)}"
            )
        if self.max_transfers is not None:
            if isinstance(self.max_transfers, bool) or not isinstance(self.max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if self.max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        return True


class MinPQ:
    """Min priority queue implemented on top of a binary heap.

    Items are stored as (priority: float, item: int) tuples.
    Insertion and removal cost O(log n).
    """

    def __init__(self):
        self.heap = []
        self.size = 0

    def insert(self, priority, item):
        """Insert an item with the given priority."""
        heapq.heappush(self.heap, (float(priority), int(item)))
        self.size += 1

    def del_min(self):
        """Remove and return the (priority, item) pair with the smallest priority."""
        if not self.heap:
            raise IndexError("priority queue is empty")
        self.size -= 1
        return heapq.heappop(self.heap)

    def is_empty(self):
        """Return True if the queue has no items."""
        return not self.heap

    def __len__(self):
        return self.size


class ShortestPath:
    """Dijkstra-based optimal path computation from one source station.

    Attributes:
        dist_to: dict station number -> actual travelled distance in meters on the chosen path.
        edge_to: dict station number -> last Edge of the chosen path (None for the source).
        transfers_to: dict station number -> number of line transfers on the chosen path.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Source station {source!r} is not part of the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self.edge_to = {}
        self.transfers_to = {}
        # Each state: (node, line, dist, transfers, penalty, key, parent_index, edge)
        self._states = []
        # (node, line) -> index of the best known state for that label
        self._best_state = {}
        # node -> index of the settled (optimal) state for that node
        self._finalized = {}
        self._run()

    def _make_key(self, dist, transfers, penalty):
        """Compute the priority key of a label according to the configured mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return transfers * LEAST_TRANSFER_WEIGHT_M + dist + penalty
        if mode == MODE_COMPREHENSIVE:
            return dist + transfers * TRANSFER_PENALTY_M + penalty
        return dist + penalty

    def _edge_penalty(self, edge):
        """Penalty of using an edge with respect to the line preferences."""
        preferred = self.config.preferred_lines
        if not preferred or edge.line in preferred:
            return 0.0
        if self.config.mode == MODE_COMPREHENSIVE:
            return PREFERENCE_PENALTY_M
        return TIEBREAK_PENALTY_M

    def _add_state(self, node, line, dist, transfers, penalty, key, parent, edge):
        """Append a new state and return its index."""
        self._states.append((node, line, dist, transfers, penalty, key, parent, edge))
        return len(self._states) - 1

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line) states."""
        max_transfers = self.config.max_transfers
        queue = MinPQ()
        start = self._add_state(self.source, None, 0.0, 0, 0.0, 0.0, -1, None)
        self._best_state[(self.source, None)] = start
        queue.insert(0.0, start)

        while not queue.is_empty():
            _, sid = queue.del_min()
            node, line, dist, transfers, penalty, _, _, _ = self._states[sid]
            # Skip stale queue entries superseded by a better label.
            if self._best_state.get((node, line)) != sid:
                continue
            if node not in self._finalized:
                self._finalized[node] = sid
                self.dist_to[node] = dist
                self.transfers_to[node] = transfers
                self.edge_to[node] = self._states[sid][7]

            for edge in self.graph.neighbors(node):
                new_transfers = transfers
                if line is not None and edge.line != line:
                    new_transfers += 1
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                new_dist = dist + edge.weight
                new_penalty = penalty + self._edge_penalty(edge)
                new_key = self._make_key(new_dist, new_transfers, new_penalty)
                label = (edge.dest, edge.line)
                current = self._best_state.get(label)
                if current is not None and self._states[current][5] <= new_key:
                    continue
                new_sid = self._add_state(
                    edge.dest, edge.line, new_dist, new_transfers, new_penalty, new_key, sid, edge
                )
                self._best_state[label] = new_sid
                queue.insert(new_key, new_sid)

    def is_reachable(self, target):
        """Return True if the target station can be reached under the configuration."""
        return target in self._finalized

    def path_with_edges(self, target):
        """Return (station numbers, edges) of the optimal path from source to target.

        The station list starts with the source and ends with the target; the edge
        list contains the edges in travel order. Unreachable targets yield ([], []).
        """
        if target not in self._finalized:
            return [], []
        sid = self._finalized[target]
        edges = []
        while True:
            state = self._states[sid]
            edge = state[7]
            if edge is None:
                break
            edges.append(edge)
            sid = state[6]
        edges.reverse()
        nodes = [self.source] + [edge.dest for edge in edges]
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line transfers on the optimal path to target (0 if unreachable)."""
        return self.transfers_to.get(target, 0)
