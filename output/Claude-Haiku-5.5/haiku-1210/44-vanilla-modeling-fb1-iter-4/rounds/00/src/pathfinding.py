"""Path calculation: priority queue, Dijkstra-based shortest path with
configurable optimisation modes, and route assembly."""
import heapq
import itertools
from typing import Optional

from fare_calculator import Sum_money, calculate_estimated_time
from models import Graph, Edge, Route, Transfer

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# In comprehensive mode, each transfer is treated as this many meters of extra cost.
TRANSFER_PENALTY_METERS = 1500.0
# Edges on lines outside the preferred set are penalised by this many meters of cost.
LINE_PREFERENCE_PENALTY_METERS = 500.0


class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum allowed number of transfers, or None for no limit.
        preferred_lines: lines favoured during routing (empty means no preference).
    """

    def __init__(self, mode: str = MODE_SHORTEST_DISTANCE, max_transfers: Optional[int] = None,
                 preferred_lines: Optional[list[str]] = None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []


class MinPQ:
    """Binary-heap min priority queue (keys compared, ties broken by insertion order)."""

    def __init__(self, capacity: int = 0):
        self.capacity = capacity
        self._heap: list = []
        self._seq = itertools.count()

    @property
    def size(self) -> int:
        """Number of items currently in the queue."""
        return len(self._heap)

    def __len__(self) -> int:
        return len(self._heap)

    def is_empty(self) -> bool:
        """Return True if the queue has no items."""
        return not self._heap

    def insert(self, key, item) -> None:
        """Insert ``item`` with priority ``key``."""
        heapq.heappush(self._heap, (key, next(self._seq), item))

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("min_key on empty queue")
        return self._heap[0][0]

    def del_min(self):
        """Remove and return the item with the smallest key."""
        _, _, item = heapq.heappop(self._heap)
        return item


class ShortestPath:
    """Dijkstra's algorithm over (station, last line) states.

    Tracking the last line makes transfers countable, which allows the
    minimum-transfer, comprehensive, and max-transfer-limited searches. The
    priority queue gives O((V+E) log V) behaviour for the shortest-distance mode.

    Attributes:
        dist_to: station number -> actual travelled distance in meters.
        transfers_to: station number -> number of transfers on the chosen path.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None):
        if not graph.has_vertex(source):
            raise ValueError(f"Source station number {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to: dict[int, float] = {}
        self.transfers_to: dict[int, int] = {}
        self._start = (source, None)
        self._best_state: dict[int, tuple] = {}
        self._edge_to: dict[tuple, tuple] = {}
        self._run()

    def _key(self, label: tuple) -> tuple:
        """Compute the comparison key of a label (weighted, transfers, distance)."""
        weighted, transfers, _ = label
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, weighted)
        if mode == MODE_COMPREHENSIVE:
            return (weighted + TRANSFER_PENALTY_METERS * transfers,)
        return (weighted,)

    def _preference_penalty(self, line: str) -> float:
        """Penalty applied to an edge that is not on a preferred line."""
        prefs = self.config.preferred_lines
        if not prefs or line in prefs:
            return 0.0
        return LINE_PREFERENCE_PENALTY_METERS

    def _run(self) -> None:
        """Execute Dijkstra's algorithm and record the best label per station."""
        labels: dict[tuple, tuple] = {self._start: (0.0, 0, 0.0)}
        pq = MinPQ()
        pq.insert(self._key(labels[self._start]), self._start)
        settled: dict[tuple, tuple] = {}
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            state = pq.del_min()
            if state in settled:
                continue
            label = labels[state]
            settled[state] = label
            node, last_line = state
            weighted, transfers, distance = label

            for edge in self.graph.adjacent(node):
                nxt = edge.other(node)
                new_transfers = transfers + (1 if last_line is not None and edge.line != last_line else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                next_state = (nxt, edge.line)
                if next_state in settled:
                    continue
                new_label = (
                    weighted + edge.distance + self._preference_penalty(edge.line),
                    new_transfers,
                    distance + edge.distance,
                )
                old = labels.get(next_state)
                if old is None or self._key(new_label) < self._key(old):
                    labels[next_state] = new_label
                    self._edge_to[next_state] = (state, edge)
                    pq.insert(self._key(new_label), next_state)

        # Pick the best settled state for each station.
        self._best_state[self.source] = self._start
        self.dist_to[self.source] = 0.0
        self.transfers_to[self.source] = 0
        for state, label in settled.items():
            node = state[0]
            if node == self.source:
                continue
            current = self._best_state.get(node)
            if current is None or self._key(label) < self._key(settled[current]):
                self._best_state[node] = state
        for node, state in self._best_state.items():
            label = settled[state] if state != self._start else (0.0, 0, 0.0)
            self.dist_to[node] = label[2]
            self.transfers_to[node] = label[1]

    def has_path_to(self, target: int) -> bool:
        """Return True if a path from the source to ``target`` satisfies the constraints."""
        return target in self._best_state

    def path_with_edges(self, target: int) -> tuple[list[int], list[Edge]]:
        """Return the station numbers and edges of the path from source to ``target``.

        Returns two empty lists if no path exists.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        nodes = [target]
        edges: list[Edge] = []
        while state != self._start:
            prev_state, edge = self._edge_to[state]
            edges.append(edge)
            nodes.append(prev_state[0])
            state = prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes along the path to ``target``."""
        _, edges = self.path_with_edges(target)
        return sum(1 for prev, nxt in zip(edges, edges[1:]) if prev.line != nxt.line)


def build_route(graph: Graph, source: int, target: int,
                config: Optional[PathfindingConfig] = None) -> Optional[Route]:
    """Compute the route between two stations and assemble its summary.

    Returns None if no route satisfies the configured constraints.
    """
    sp = ShortestPath(graph, source, config)
    if not sp.has_path_to(target):
        return None
    numbers, edges = sp.path_with_edges(target)
    stations = [graph.name_of(number) for number in numbers]
    distance = float(sum(edge.distance for edge in edges))

    lines: list[str] = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    transfers: list[Transfer] = []
    for i in range(1, len(edges)):
        if edges[i - 1].line != edges[i].line:
            transfers.append(Transfer(station_name=stations[i],
                                      line_names=[edges[i - 1].line, edges[i].line]))
    transfer_count = len(transfers)

    fare = Sum_money(distance)
    estimated_time = calculate_estimated_time(distance, transfer_count)
    return Route(
        stations=stations,
        edges=edges,
        total_distance_meters=distance,
        total_fare=fare,
        transfer_count=transfer_count,
        estimated_time_minutes=estimated_time,
        lines=lines,
        transfers=transfers,
    )
