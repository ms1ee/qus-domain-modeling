"""Shortest path computation on the subway graph.

Dijkstra's algorithm runs over labelled states ``(station, line)`` so that
line changes (transfers) can be counted and limited. The priority queue is a
binary heap (``MinPQ``), giving O((V + E) log V) behaviour.

Query modes:
    shortest_distance: minimise the travelled distance.
    least_transfer:    minimise the number of transfers, then distance.
    comprehensive:     minimise distance + TRANSFER_PENALTY_METERS * transfers.

Line preference: each segment on a line outside ``preferred_lines`` adds
NON_PREFERRED_PENALTY_METERS to the search cost (the reported distance is the
real travelled distance). Preferred lines therefore win unless a route on
other lines is clearly shorter.
"""

import heapq
import itertools
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

try:
    from .models import Edge, Graph
except ImportError:
    from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Each transfer is worth this many meters in the composite score.
TRANSFER_PENALTY_METERS = 2000
# Each segment on a non-preferred line is worth this many meters in the search cost.
NON_PREFERRED_PENALTY_METERS = 500

State = Tuple[int, Optional[str]]


class PathNotFoundError(Exception):
    """Raised when no route satisfies the query constraints."""


class MinPQ:
    """Binary-heap min priority queue (ties resolved by insertion order)."""

    def __init__(self) -> None:
        self._heap: List[Tuple[Any, int, Any]] = []
        self._seq = itertools.count()

    def insert(self, item: Any, priority: Any) -> None:
        """Insert ``item`` with the given priority."""
        heapq.heappush(self._heap, (priority, next(self._seq), item))

    def del_min(self) -> Tuple[Any, Any]:
        """Remove and return ``(item, priority)`` with the smallest priority."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        priority, _, item = heapq.heappop(self._heap)
        return item, priority

    def min(self) -> Tuple[Any, Any]:
        """Return ``(item, priority)`` with the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        priority, _, item = self._heap[0]
        return item, priority

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._heap

    def __len__(self) -> int:
        return len(self._heap)


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: Lines preferred by the passenger.
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[Sequence[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines or [])

    def __repr__(self) -> str:
        return (
            f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
            f"preferred_lines={self.preferred_lines!r})"
        )


def _make_cost(mode: str, penalized: int, transfers: int, nonpref: int) -> Tuple[int, ...]:
    """Build the lexicographic cost tuple for a label according to the mode.

    ``penalized`` is the distance plus line-preference penalties. Every
    component is non-decreasing along a path, which keeps Dijkstra correct.
    """
    if mode == MODE_LEAST_TRANSFER:
        return (transfers, penalized, nonpref)
    if mode == MODE_COMPREHENSIVE:
        return (penalized + TRANSFER_PENALTY_METERS * transfers, nonpref)
    return (penalized, transfers, nonpref)


class _Label:
    """Best known label of a state during the search."""

    __slots__ = ("cost", "distance", "penalized", "transfers", "nonpref", "prev", "edge")

    def __init__(self, cost, distance, penalized, transfers, nonpref, prev, edge) -> None:
        self.cost = cost
        self.distance = distance
        self.penalized = penalized
        self.transfers = transfers
        self.nonpref = nonpref
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Dijkstra-based path search from a single source station.

    Attributes:
        dist_to: Mapping from station number to the travelled distance (meters)
            of the best route found to that station.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_vertex(source):
            raise ValueError(f"unknown source station number: {source}")
        self._graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to: Dict[int, int] = {}
        self._labels: Dict[State, _Label] = {}
        self._best: Dict[int, State] = {}
        self._start: State = (source, None)
        self._run()

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over (station, line) states."""
        cfg = self.config
        preferred: Set[str] = set(cfg.preferred_lines)
        max_transfers = cfg.max_transfers
        mode = cfg.mode

        start = self._start
        labels = self._labels
        labels[start] = _Label(_make_cost(mode, 0, 0, 0), 0, 0, 0, 0, None, None)

        pq = MinPQ()
        pq.insert(start, labels[start].cost)
        settled: Set[State] = set()

        while not pq.is_empty():
            state, _ = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            node, line = state
            current = labels[state]

            for edge in self._graph.adjacent(node):
                nstate: State = (edge.dest, edge.line)
                if nstate in settled:
                    continue
                # Changing lines at this station counts as one transfer.
                transfers = current.transfers
                if line is not None and edge.line != line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue
                distance = current.distance + edge.weight
                off_preference = bool(preferred) and edge.line not in preferred
                penalized = current.penalized + edge.weight
                if off_preference:
                    penalized += NON_PREFERRED_PENALTY_METERS
                nonpref = current.nonpref + (1 if off_preference else 0)
                cost = _make_cost(mode, penalized, transfers, nonpref)
                old = labels.get(nstate)
                if old is None or cost < old.cost:
                    labels[nstate] = _Label(cost, distance, penalized, transfers, nonpref, state, edge)
                    pq.insert(nstate, cost)

        # Pick the best label of every station across all of its line states.
        best: Dict[int, State] = {}
        for st in labels:
            node = st[0]
            if node not in best or labels[st].cost < labels[best[node]].cost:
                best[node] = st
        best[self.source] = start
        self._best = best
        self.dist_to = {node: labels[st].distance for node, st in best.items()}

    def has_path_to(self, target: int) -> bool:
        """Return True if ``target`` is reachable under the query constraints."""
        return target in self._best

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Reconstruct the route from the source to ``target``.

        Returns:
            ``(stations, edges)`` where ``stations`` lists station numbers from
            source to target and ``edges`` lists the traversed edges in order.
            Both lists are empty if the target is unreachable.
        """
        if target not in self._best:
            return [], []
        state = self._best[target]
        nodes: List[int] = []
        edges: List[Edge] = []
        while state is not None:
            label = self._labels[state]
            nodes.append(state[0])
            if label.edge is not None:
                edges.append(label.edge)
            state = label.prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of transfers on the best route to ``target`` (0 if unreachable)."""
        if target not in self._best:
            return 0
        return self._labels[self._best[target]].transfers


class PathResult:
    """A computed route with derived information.

    Attributes:
        stations: Station numbers from source to target.
        edges: Traversed edges in order.
        distance: Total distance in meters.
        transfers: Number of transfers.
    """

    def __init__(self, stations: List[int], edges: List[Edge], distance: int, transfers: int) -> None:
        self.stations = stations
        self.edges = edges
        self.distance = distance
        self.transfers = transfers

    def lines_used(self) -> List[str]:
        """Return the unique line names used, in travel order."""
        result: List[str] = []
        for edge in self.edges:
            if edge.line not in result:
                result.append(edge.line)
        return result

    def segments(self) -> List[Tuple[str, List[int]]]:
        """Split the route into per-line segments.

        Each segment is ``(line, stations)``. Consecutive segments share the
        transfer station as their boundary.
        """
        if not self.edges:
            return []
        segs: List[Tuple[str, List[int]]] = []
        current_line = self.edges[0].line
        current = [self.stations[0]]
        for i, edge in enumerate(self.edges):
            if edge.line != current_line:
                segs.append((current_line, current))
                current_line = edge.line
                current = [self.stations[i]]
            current.append(self.stations[i + 1])
        segs.append((current_line, current))
        return segs

    def transfer_stations(self) -> List[Tuple[int, str, str]]:
        """Return ``(station, from_line, to_line)`` for every transfer on the route."""
        result: List[Tuple[int, str, str]] = []
        for i in range(1, len(self.edges)):
            prev_edge, next_edge = self.edges[i - 1], self.edges[i]
            if prev_edge.line != next_edge.line:
                result.append((self.stations[i], prev_edge.line, next_edge.line))
        return result


def find_path(graph: Graph, source: int, target: int, config: Optional[PathfindingConfig] = None) -> PathResult:
    """Compute the best route between two stations.

    Raises:
        ValueError: If source and target are identical or unknown.
        PathNotFoundError: If no route satisfies the constraints.
    """
    if source == target:
        raise ValueError("source and target must be different stations")
    search = ShortestPath(graph, source, config)
    stations, edges = search.path_with_edges(target)
    if not stations:
        cfg = search.config
        if cfg.max_transfers is not None:
            raise PathNotFoundError(
                f"no route found within the maximum of {cfg.max_transfers} transfers"
            )
        raise PathNotFoundError("no route found between the selected stations")
    distance = sum(e.weight for e in edges)
    return PathResult(stations, edges, distance, search.get_transfer_count(target))
