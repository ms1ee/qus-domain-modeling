"""Path-finding: priority queue, search configuration and Dijkstra shortest path.

The search runs Dijkstra's algorithm over states of the form
``(station_number, line_of_last_edge, transfers_so_far)``. Tracking the line
of the last edge lets the algorithm detect line changes (transfers) at
multi-line interchange stations. Transfer counts are kept in the state only
when a maximum transfer limit is configured, which keeps the state space small
in the unconstrained case.
"""

import heapq
import itertools

from errors import PathNotFoundError

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Cost added per transfer in comprehensive mode (expressed in meters).
TRANSFER_PENALTY_METERS = 1000.0
# Very large per-transfer cost used so that least_transfer minimises transfers first.
LEAST_TRANSFER_WEIGHT = 1.0e7
# Cost added for travelling on a line that is not in the preferred list (meters).
LINE_PREFERENCE_PENALTY_METERS = 500.0


class MinPQ:
    """Min-priority queue implemented on top of a binary heap.

    Items with equal priority are dequeued in insertion order. Each heap entry
    is ``(priority, sequence_number, item)`` so that items never need to be
    comparable with each other.
    """

    def __init__(self):
        self.heap = []
        self.size = 0
        self._counter = itertools.count()

    def insert(self, priority, item):
        """Insert ``item`` with the given ``priority``."""
        heapq.heappush(self.heap, (priority, next(self._counter), item))
        self.size += 1

    def del_min(self):
        """Remove and return ``(priority, item)`` with the smallest priority."""
        if self.size == 0:
            raise IndexError("priority queue is empty")
        priority, _, item = heapq.heappop(self.heap)
        self.size -= 1
        return priority, item

    def min_priority(self):
        """Return the smallest priority without removing the item."""
        if self.size == 0:
            raise IndexError("priority queue is empty")
        return self.heap[0][0]

    def is_empty(self):
        """Return True if the queue holds no items."""
        return self.size == 0

    def __len__(self):
        return self.size


class PathfindingConfig:
    """Configuration of a shortest-path search.

    Attributes:
        mode: one of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: maximum number of allowed transfers, or None for no limit.
        preferred_lines: list of line names that are preferred; travelling on
            other lines incurs a small penalty when this list is not empty.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unsupported mode '{mode}'")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class _Label:
    """Best known cost information for a search state."""

    __slots__ = ("cost", "distance", "transfers")

    def __init__(self, cost, distance, transfers):
        self.cost = cost
        self.distance = distance
        self.transfers = transfers


class ShortestPath:
    """Dijkstra-based shortest path from a source station over the subway graph.

    Attributes:
        dist_to: dict mapping station number -> actual distance in meters of
            the chosen path from the source.
        predecessors: dict mapping search state -> (previous_state, Edge) or
            None for the source state. Used to backtrack complete paths.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self.predecessors = {}
        self._labels = {}
        self._best_state = {}
        self._run()

    # ------------------------------------------------------------------
    # Search internals
    # ------------------------------------------------------------------
    def _make_state(self, node, line, transfers):
        """Build a search state, dropping the transfer count when unconstrained."""
        if self.config.max_transfers is None:
            transfers = 0
        return (node, line, transfers)

    def _edge_cost(self, edge, transfer):
        """Return the search cost contribution of traversing ``edge``."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            cost = edge.weight + (LEAST_TRANSFER_WEIGHT if transfer else 0.0)
        elif mode == MODE_COMPREHENSIVE:
            cost = edge.weight + (TRANSFER_PENALTY_METERS if transfer else 0.0)
        else:
            cost = edge.weight
        if self.config.preferred_lines and edge.line not in self.config.preferred_lines:
            cost += LINE_PREFERENCE_PENALTY_METERS
        return cost

    def _run(self):
        """Execute Dijkstra's algorithm and record the best state per station."""
        max_transfers = self.config.max_transfers
        start = (self.source, None, 0)
        self._labels[start] = _Label(0.0, 0.0, 0)
        self.predecessors[start] = None

        queue = MinPQ()
        queue.insert(0.0, start)
        settled = set()

        while not queue.is_empty():
            _, state = queue.del_min()
            if state in settled:
                continue
            settled.add(state)
            label = self._labels[state]
            node, line, _ = state

            for edge in self.graph.adjacent(node):
                transfer = line is not None and edge.line != line
                transfers = label.transfers + (1 if transfer else 0)
                if max_transfers is not None and transfers > max_transfers:
                    continue
                new_cost = label.cost + self._edge_cost(edge, transfer)
                next_state = self._make_state(edge.other(node), edge.line, transfers)
                if next_state in settled:
                    continue
                existing = self._labels.get(next_state)
                if existing is None or new_cost < existing.cost:
                    self._labels[next_state] = _Label(
                        new_cost, label.distance + edge.weight, transfers
                    )
                    self.predecessors[next_state] = (state, edge)
                    queue.insert(new_cost, next_state)

        # Pick, for every station, the cheapest state that reaches it.
        for state, label in self._labels.items():
            node = state[0]
            best = self._best_state.get(node)
            if best is None or label.cost < self._labels[best].cost:
                self._best_state[node] = state
                self.dist_to[node] = label.distance

    def _best_state_or_raise(self, target):
        """Return the best search state for ``target`` or raise PathNotFoundError."""
        if target not in self._best_state:
            raise PathNotFoundError(f"no route found to station {target} under the given constraints")
        return self._best_state[target]

    # ------------------------------------------------------------------
    # Public query API
    # ------------------------------------------------------------------
    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the configured constraints."""
        return target in self._best_state

    def distance_to(self, target):
        """Return the distance in meters of the chosen path to ``target``."""
        self._best_state_or_raise(target)
        return self.dist_to[target]

    def path_with_edges(self, target):
        """Return ``(station_numbers, edges)`` for the best path from source to target.

        ``station_numbers`` starts with the source and ends with ``target``.
        ``edges`` contains the Edge objects traversed between consecutive stations.
        """
        state = self._best_state_or_raise(target)
        nodes = []
        edges = []
        while True:
            nodes.append(state[0])
            predecessor = self.predecessors[state]
            if predecessor is None:
                break
            state, edge = predecessor
            edges.append(edge)
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the best path to ``target``."""
        state = self._best_state_or_raise(target)
        return self._labels[state].transfers
