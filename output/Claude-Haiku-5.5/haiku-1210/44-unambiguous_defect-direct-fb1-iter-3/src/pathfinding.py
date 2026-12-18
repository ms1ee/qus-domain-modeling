"""Path calculation: priority queue and Dijkstra's shortest path algorithm.

Dijkstra runs over states ``(station_number, line_used_to_arrive)`` so that
transfers (line changes at interchange stations) can be counted and limited.
"""

from typing import Dict, List, Optional, Tuple

from models import Edge, Graph

MODES = ("shortest_distance", "least_transfer", "comprehensive")

# Extra cost (in meters-equivalent) charged for each transfer in comprehensive mode.
TRANSFER_PENALTY_M = 1000
# Extra cost (in meters-equivalent) charged for each edge not on a preferred line.
PREFERENCE_PENALTY_M = 800

State = Tuple[int, Optional[str]]


def _line_key(line):
    return str(line).strip().lower()


class MinPQ:
    """Binary min-heap priority queue of (key, value) pairs.

    Keys are compared with ``<``; values are never compared.
    """

    def __init__(self):
        self._heap: List[Tuple[object, object]] = []

    def insert(self, key, value):
        """Insert a value with the given priority key."""
        heap = self._heap
        heap.append((key, value))
        k = len(heap) - 1
        while k > 0:
            parent = (k - 1) // 2
            if heap[k][0] < heap[parent][0]:
                heap[k], heap[parent] = heap[parent], heap[k]
                k = parent
            else:
                break

    def del_min(self):
        """Remove and return the (key, value) pair with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        heap = self._heap
        top = heap[0]
        last = heap.pop()
        if heap:
            heap[0] = last
            self._sink(0)
        return top

    def _sink(self, k):
        heap = self._heap
        n = len(heap)
        while True:
            left = 2 * k + 1
            right = left + 1
            smallest = k
            if left < n and heap[left][0] < heap[smallest][0]:
                smallest = left
            if right < n and heap[right][0] < heap[smallest][0]:
                smallest = right
            if smallest == k:
                break
            heap[k], heap[smallest] = heap[smallest], heap[k]
            k = smallest

    def min(self):
        """Return the smallest (key, value) pair without removing it."""
        if not self._heap:
            raise IndexError("min from an empty priority queue")
        return self._heap[0]

    def is_empty(self):
        return not self._heap

    def size(self):
        return len(self._heap)

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of MODES.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: Line names to prefer (other lines are penalized softly).
    """

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []
        self.validate()

    def validate(self):
        """Raise ValueError if any attribute is invalid."""
        if self.mode not in MODES:
            raise ValueError(f"Unsupported mode '{self.mode}'; choose from {', '.join(MODES)}")
        if self.max_transfers is not None:
            if isinstance(self.max_transfers, bool) or not isinstance(self.max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if self.max_transfers < 0:
                raise ValueError("max_transfers cannot be negative")
        for line in self.preferred_lines:
            if not isinstance(line, str):
                raise ValueError("preferred_lines must contain strings")


class ShortestPath:
    """Dijkstra-based path finder from a single source station.

    Attributes:
        dist_to: Mapping station number -> actual travelled distance (meters)
            of the chosen path from the source.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Source station {source} is not in the graph")
        self.graph: Graph = graph
        self.source: int = source
        self.config: PathfindingConfig = config if config is not None else PathfindingConfig()
        self.config.validate()
        self._mode = self.config.mode
        self._preferred = {_line_key(l) for l in self.config.preferred_lines}
        self._arity = 2 if self._mode == "least_transfer" else 1
        self.dist_to: Dict[int, int] = {}
        self._cost: Dict[State, tuple] = {}
        self._transfers: Dict[State, int] = {}
        self._dist: Dict[State, int] = {}
        self._pred: Dict[State, Optional[Tuple[State, Edge]]] = {}
        self._best_state: Dict[int, State] = {}
        self._run()

    def _step(self, transfer_flag, edge):
        """Return the cost increment of traversing ``edge``."""
        distance_cost = edge.distance
        if self._preferred and _line_key(edge.line) not in self._preferred:
            distance_cost += PREFERENCE_PENALTY_M
        if self._mode == "least_transfer":
            return (transfer_flag, distance_cost)
        if self._mode == "comprehensive":
            return (distance_cost + TRANSFER_PENALTY_M * transfer_flag,)
        return (distance_cost,)

    def _run(self):
        """Execute Dijkstra's algorithm with a binary-heap priority queue."""
        start: State = (self.source, None)
        zero = (0,) * self._arity
        self._cost[start] = zero
        self._transfers[start] = 0
        self._dist[start] = 0
        self._pred[start] = None

        pq = MinPQ()
        pq.insert(zero, start)
        done = set()
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            cost, state = pq.del_min()
            if state in done or cost != self._cost[state]:
                continue
            done.add(state)
            node, line = state
            if node not in self.dist_to:
                self.dist_to[node] = self._dist[state]
                self._best_state[node] = state

            for edge in self.graph.adj(node):
                nxt = edge.other(node)
                flag = 1 if (line is not None and line != edge.line) else 0
                transfers = self._transfers[state] + flag
                if max_transfers is not None and transfers > max_transfers:
                    continue
                next_state: State = (nxt, edge.line)
                if next_state in done:
                    continue
                step = self._step(flag, edge)
                new_cost = tuple(a + b for a, b in zip(cost, step))
                old_cost = self._cost.get(next_state)
                if old_cost is None or new_cost < old_cost:
                    self._cost[next_state] = new_cost
                    self._transfers[next_state] = transfers
                    self._dist[next_state] = self._dist[state] + edge.distance
                    self._pred[next_state] = (state, edge)
                    pq.insert(new_cost, next_state)

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the current configuration."""
        return target in self._best_state

    def distance_to(self, target):
        """Return the travelled distance (meters) to ``target``.

        Raises:
            ValueError: If the target is unreachable.
        """
        if target not in self._best_state:
            raise ValueError(f"No path to station {target}")
        return self.dist_to[target]

    def path_with_edges(self, target):
        """Return the path to ``target`` as (station numbers, edges).

        The station list starts with the source and ends with the target;
        the edge list has one element fewer.

        Raises:
            ValueError: If the target is unreachable.
        """
        if target not in self._best_state:
            raise ValueError(f"No path to station {target}")
        state = self._best_state[target]
        nodes: List[int] = []
        edges: List[Edge] = []
        while True:
            nodes.append(state[0])
            pred = self._pred[state]
            if pred is None:
                break
            prev_state, edge = pred
            edges.append(edge)
            state = prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to ``target``.

        Raises:
            ValueError: If the target is unreachable.
        """
        if target not in self._best_state:
            raise ValueError(f"No path to station {target}")
        return self._transfers[self._best_state[target]]
