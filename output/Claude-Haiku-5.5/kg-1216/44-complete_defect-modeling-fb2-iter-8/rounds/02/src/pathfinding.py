"""Shortest path computation over the subway graph.

Dijkstra's algorithm is run on search states (station, arriving line, transfers used).
The arriving line allows transfer counting; the transfer count is part of the state only
when a maximum transfer limit is configured, which keeps the search bounded.
A binary-heap priority queue (MinPQ) gives O((V+E) log V) behaviour.
"""

import math
from typing import Dict, List, Optional, Tuple

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Cost added per transfer in least_transfer mode; larger than any realistic total distance.
TRANSFER_COST_LEAST = 1e9
# Equivalent distance penalty (meters) per transfer in comprehensive mode.
TRANSFER_PENALTY_COMPREHENSIVE = 500.0
# Penalty (meters) added for each edge that is not on a preferred line.
PREFERENCE_PENALTY = 300.0

State = Tuple[int, Optional[str], int]


class MinPQ:
    """Binary min-heap priority queue of (key, value) pairs."""

    def __init__(self) -> None:
        self.heap: List[Tuple[float, object]] = []

    @property
    def size(self) -> int:
        """Number of items currently in the queue."""
        return len(self.heap)

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self.heap

    isEmpty = is_empty

    def insert(self, key: float, value: object) -> None:
        """Insert a value with the given priority key."""
        self.heap.append((key, value))
        self._swim(len(self.heap) - 1)

    push = insert

    def del_min(self) -> Tuple[float, object]:
        """Remove and return the (key, value) pair with the smallest key."""
        if not self.heap:
            raise IndexError("priority queue is empty")
        top = self.heap[0]
        last = self.heap.pop()
        if self.heap:
            self.heap[0] = last
            self._sink(0)
        return top

    delMin = del_min
    pop = del_min

    def min_key(self) -> float:
        """Return the smallest key without removing it."""
        if not self.heap:
            raise IndexError("priority queue is empty")
        return self.heap[0][0]

    def _swim(self, k: int) -> None:
        """Move the item at index k up until the heap property holds."""
        while k > 0:
            parent = (k - 1) // 2
            if self.heap[k][0] < self.heap[parent][0]:
                self.heap[k], self.heap[parent] = self.heap[parent], self.heap[k]
                k = parent
            else:
                break

    def _sink(self, k: int) -> None:
        """Move the item at index k down until the heap property holds."""
        n = len(self.heap)
        while True:
            left = 2 * k + 1
            right = left + 1
            smallest = k
            if left < n and self.heap[left][0] < self.heap[smallest][0]:
                smallest = left
            if right < n and self.heap[right][0] < self.heap[smallest][0]:
                smallest = right
            if smallest == k:
                break
            self.heap[k], self.heap[smallest] = self.heap[smallest], self.heap[k]
            k = smallest


class PathfindingConfig:
    """Options controlling how the shortest path is searched.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum number of line changes allowed, or None for no limit.
        preferred_lines: Lines preferred by the user; other lines are penalized when non-empty.
    """

    def __init__(self, mode: str = MODE_SHORTEST_DISTANCE,
                 max_transfers: Optional[int] = None,
                 preferred_lines: Optional[List[str]] = None) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None and (not isinstance(max_transfers, int) or max_transfers < 0):
            raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines or [])


class ShortestPath:
    """Dijkstra-based shortest path from a source station to every reachable station.

    Attributes:
        dist_to: Station number -> total distance in meters of the chosen route.
        previous: Station number -> predecessor station number on the chosen route.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to: Dict[int, float] = {}
        self.previous: Dict[int, int] = {}
        self._state_cost: Dict[State, float] = {}
        self._state_dist: Dict[State, float] = {}
        self._state_prev: Dict[State, Optional[State]] = {}
        self._state_edge: Dict[State, Edge] = {}
        self._best_state: Dict[int, State] = {}
        self._run()

    def _step_cost(self, edge: Edge, transfer_delta: int) -> float:
        """Search cost of traversing an edge, according to the configured mode."""
        cost = edge.weight
        if self.config.mode == MODE_LEAST_TRANSFER:
            cost += transfer_delta * TRANSFER_COST_LEAST
        elif self.config.mode == MODE_COMPREHENSIVE:
            cost += transfer_delta * TRANSFER_PENALTY_COMPREHENSIVE
        prefs = self.config.preferred_lines
        if prefs and edge.line not in prefs:
            cost += PREFERENCE_PENALTY
        return cost

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over the state space."""
        max_t = self.config.max_transfers
        start: State = (self.source, None, 0)
        self._state_cost[start] = 0.0
        self._state_dist[start] = 0.0
        self._state_prev[start] = None

        pq = MinPQ()
        pq.insert(0.0, start)
        settled = set()

        while not pq.is_empty():
            cost, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            node, line, trans = state

            for edge in self.graph.neighbors(node):
                nxt = edge.other(node)
                delta = 1 if (line is not None and line != edge.line) else 0
                new_trans = trans + delta
                if max_t is not None:
                    if new_trans > max_t:
                        continue
                    next_trans = new_trans
                else:
                    next_trans = 0
                nstate: State = (nxt, edge.line, next_trans)
                if nstate in settled:
                    continue
                ncost = cost + self._step_cost(edge, delta)
                if ncost < self._state_cost.get(nstate, math.inf):
                    self._state_cost[nstate] = ncost
                    self._state_dist[nstate] = self._state_dist[state] + edge.weight
                    self._state_prev[nstate] = state
                    self._state_edge[nstate] = edge
                    pq.insert(ncost, nstate)

        # Pick the cheapest state for every reachable station and expose distances/predecessors.
        for state, cost in self._state_cost.items():
            node = state[0]
            best = self._best_state.get(node)
            if best is None or cost < self._state_cost[best]:
                self._best_state[node] = state

        for node, state in self._best_state.items():
            self.dist_to[node] = self._state_dist[state]
            prev = self._state_prev.get(state)
            if prev is not None:
                self.previous[node] = prev[0]

    def is_reachable(self, target: int) -> bool:
        """Return True if the target station can be reached under the configuration."""
        return target in self._best_state

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return the station numbers and the edges of the shortest path to target.

        Returns ([], []) if the target is unreachable. For target == source,
        returns ([source], []).
        """
        if target not in self._best_state:
            return [], []
        state: Optional[State] = self._best_state[target]
        nodes: List[int] = []
        edges: List[Edge] = []
        while state is not None:
            nodes.append(state[0])
            prev = self._state_prev.get(state)
            if prev is None:
                break
            edges.append(self._state_edge[state])
            state = prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes along the shortest path to target."""
        _, edges = self.path_with_edges(target)
        count = 0
        for i in range(len(edges) - 1):
            if edges[i].line != edges[i + 1].line:
                count += 1
        return count
