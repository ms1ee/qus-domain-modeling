"""Shortest-path computation for the subway network.

The module provides:

* ``MinPQ``: a binary-heap based minimum priority queue.
* ``PathfindingConfig``: query options (mode, transfer limit, line preference).
* ``ShortestPath``: Dijkstra's algorithm executed with ``MinPQ``.

Search is performed over states ``(station, line_of_last_edge, transfers)``
so that the number of line changes can be tracked exactly, which allows the
transfer limit to be enforced and the transfer count to be reported. Keys are
tuples that are compared lexicographically; all key increments are
non-negative, so Dijkstra's algorithm remains correct.

Complexity: with a binary heap the running time is O((V + E) log V) in the
number of stations V and connections E (multiplied by the bounded number of
line/transfer states per station).
"""
import heapq
import itertools
import math

from models import Edge  # noqa: F401  (re-exported for type clarity)

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Transfer limit used when the caller does not specify one (bounds the search).
DEFAULT_TRANSFER_LIMIT = 10
# Extra cost (in meters) of each transfer in "comprehensive" mode.
TRANSFER_PENALTY_METERS = 1000.0
# Extra cost (in meters) of each edge not on a preferred line.
PREFERENCE_PENALTY_METERS = 500.0


class MinPQ:
    """Minimum priority queue implemented on top of ``heapq`` (binary heap).

    Items are stored as ``(key, sequence, item)`` triples so that items never
    need to be comparable and ties are broken by insertion order.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert ``item`` with priority ``key``."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return the item with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        return heapq.heappop(self._heap)[2]

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("min_key from an empty priority queue")
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    @property
    def size(self):
        """Number of items currently in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """Options controlling a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum number of allowed transfers, or None for no limit.
        preferred_lines: Line names favoured by the search. Edges on other
            lines receive a penalty, so preferred lines are used when possible.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unknown path query mode '{mode}'")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []


class _Record:
    """Best known information about a search state."""

    __slots__ = ("key", "distance", "penalty", "transfers", "prev", "edge")

    def __init__(self, key, distance, penalty, transfers, prev, edge):
        self.key = key
        self.distance = distance
        self.penalty = penalty
        self.transfers = transfers
        self.prev = prev
        self.edge = edge


def _make_key(mode, distance, penalty, transfers):
    """Build the lexicographic priority key for a state according to ``mode``."""
    if mode == MODE_LEAST_TRANSFER:
        return (transfers, distance + penalty)
    if mode == MODE_COMPREHENSIVE:
        return (distance + penalty + TRANSFER_PENALTY_METERS * transfers, transfers)
    return (distance + penalty, transfers)


class ShortestPath:
    """Dijkstra's shortest path computation from a single source station.

    Attributes:
        dist_to: Mapping ``station number -> travelled distance (meters)`` for
            every station reached by the search, along the chosen path.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"source station number {source} is not in the graph")
        self._graph = graph
        self._source = source
        self._config = config if config is not None else PathfindingConfig()
        self._limit = (self._config.max_transfers
                       if self._config.max_transfers is not None
                       else DEFAULT_TRANSFER_LIMIT)
        self._records = {}
        self._best_state = {}
        self.dist_to = {}
        self._search()

    def _search(self):
        """Run Dijkstra's algorithm over (station, line, transfers) states."""
        mode = self._config.mode
        preferred = set(self._config.preferred_lines)

        start = (self._source, None, 0)
        start_key = _make_key(mode, 0.0, 0.0, 0)
        self._records[start] = _Record(start_key, 0.0, 0.0, 0, None, None)

        pq = MinPQ()
        pq.insert(start_key, start)
        settled = set()

        while not pq.is_empty():
            state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)

            node, line, transfers = state
            record = self._records[state]
            # The first settled state of a station is its best one.
            if node not in self._best_state:
                self._best_state[node] = state
                self.dist_to[node] = record.distance

            for edge in self._graph.adjacent(node):
                nxt = edge.other_end(node)
                if nxt == node:
                    continue
                # Changing line at this station counts as one transfer.
                new_transfers = transfers + (1 if line is not None and edge.line != line else 0)
                if new_transfers > self._limit:
                    continue
                extra = PREFERENCE_PENALTY_METERS if preferred and edge.line not in preferred else 0.0
                distance = record.distance + edge.weight
                penalty = record.penalty + extra
                key = _make_key(mode, distance, penalty, new_transfers)
                new_state = (nxt, edge.line, new_transfers)
                if new_state in settled:
                    continue
                old = self._records.get(new_state)
                if old is None or key < old.key:
                    self._records[new_state] = _Record(key, distance, penalty,
                                                       new_transfers, state, edge)
                    pq.insert(key, new_state)

    # ----- queries ------------------------------------------------------
    def has_path_to(self, target):
        """Return True if ``target`` is reachable from the source."""
        return target in self._best_state

    def distance_to(self, target):
        """Return the path distance in meters, or ``math.inf`` if unreachable."""
        return self.dist_to.get(target, math.inf)

    def path_with_edges(self, target):
        """Reconstruct the path from the source to ``target``.

        Returns:
            A tuple ``(stations, edges)`` where ``stations`` is the ordered list
            of station numbers from source to target and ``edges`` the ordered
            list of ``Edge`` objects between consecutive stations. Both lists
            are empty if ``target`` is unreachable.
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []
        chain = []
        current = state
        while current is not None:
            chain.append(current)
            current = self._records[current].prev
        chain.reverse()
        stations = [s[0] for s in chain]
        edges = [self._records[s].edge for s in chain[1:]]
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to ``target`` (0 if unreachable)."""
        state = self._best_state.get(target)
        return state[2] if state is not None else 0
