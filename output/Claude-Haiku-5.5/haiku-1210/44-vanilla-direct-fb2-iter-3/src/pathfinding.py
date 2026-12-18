"""Shortest path computation (Dijkstra with a binary-heap priority queue).

Three query modes are supported:

* ``shortest_distance`` - minimise total meters travelled.
* ``least_transfer``    - minimise the number of line transfers, then meters.
* ``comprehensive``     - composite score: meters + weighted transfers.

When preferred lines are configured, the search first minimises the number
of edges that are *not* on a preferred line; the mode criterion is applied
only among routes with the fewest such edges.

Search states are ``(station, line_of_last_edge, t)``. The transfer count
``t`` is part of the state only when a maximum transfer limit is set (which
bounds the state space). Otherwise it is kept as a label of the best path to
the state, so the search always terminates.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

try:  # when imported as part of the ``src`` package
    from .models import Edge, Graph, SubwayNetwork
except ImportError:  # when the src/ directory itself is on sys.path
    from models import Edge, Graph, SubwayNetwork

MODES: Tuple[str, ...] = ("shortest_distance", "least_transfer", "comprehensive")

# Score (in meter-equivalents) added per transfer in comprehensive mode.
COMPOSITE_TRANSFER_WEIGHT: float = 1000.0

State = Tuple[int, Optional[str], int]


class PathNotFoundError(Exception):
    """Raised when no route satisfies the query constraints."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of :data:`MODES`.
        max_transfers: Maximum number of transfers allowed, or None.
        preferred_lines: Lines that are preferred when routing.
    """

    def __init__(self, mode: str = "shortest_distance",
                 max_transfers: Optional[int] = None,
                 preferred_lines: Optional[List[str]] = None) -> None:
        if mode not in MODES:
            raise ValueError(f"unknown mode '{mode}', expected one of {MODES}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines or [])


class MinPQ:
    """Binary min-heap priority queue.

    Items with equal keys are dequeued in insertion order, and items are
    never compared directly (so they may be of any type).
    """

    def __init__(self) -> None:
        self._keys: List[Any] = []
        self._items: List[Any] = []
        self._seqs: List[int] = []
        self._counter = 0

    def __len__(self) -> int:
        return len(self._keys)

    def is_empty(self) -> bool:
        """Return True if the queue is empty."""
        return not self._keys

    def _less(self, i: int, j: int) -> bool:
        if self._keys[i] != self._keys[j]:
            return self._keys[i] < self._keys[j]
        return self._seqs[i] < self._seqs[j]

    def _swap(self, i: int, j: int) -> None:
        for lst in (self._keys, self._items, self._seqs):
            lst[i], lst[j] = lst[j], lst[i]

    def _swim(self, k: int) -> None:
        while k > 0:
            parent = (k - 1) // 2
            if not self._less(k, parent):
                break
            self._swap(k, parent)
            k = parent

    def _sink(self, k: int) -> None:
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

    def insert(self, key: Any, item: Any) -> None:
        """Insert an item with the given priority key."""
        self._keys.append(key)
        self._items.append(item)
        self._seqs.append(self._counter)
        self._counter += 1
        self._swim(len(self._keys) - 1)

    def min_key(self) -> Any:
        """Return the smallest key without removing it."""
        if self.is_empty():
            raise IndexError("priority queue is empty")
        return self._keys[0]

    def min_item(self) -> Any:
        """Return the item with the smallest key without removing it."""
        if self.is_empty():
            raise IndexError("priority queue is empty")
        return self._items[0]

    def del_min(self) -> Tuple[Any, Any]:
        """Remove and return ``(key, item)`` with the smallest key."""
        if self.is_empty():
            raise IndexError("priority queue underflow")
        last = len(self._keys) - 1
        self._swap(0, last)
        key = self._keys.pop()
        item = self._items.pop()
        self._seqs.pop()
        if self._keys:
            self._sink(0)
        return key, item


class ShortestPath:
    """Dijkstra's algorithm from a single source station.

    Attributes:
        dist_to: Station number -> meters travelled along the chosen route.
            Only reachable stations are present.
    """

    def __init__(self, graph: Graph, source: int,
                 config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_vertex(source):
            raise ValueError(f"unknown source vertex {source}")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to: Dict[int, float] = {}
        self._transfers_to: Dict[int, int] = {}
        self._best_state: Dict[int, State] = {}
        self._parent: Dict[State, Tuple[State, Edge]] = {}
        self._run()

    def _key(self, off: int, transfers: int, meters: float) -> Tuple[float, ...]:
        """Priority key of a search label according to the query mode.

        ``off`` (edges not on a preferred line) is always the primary term.
        """
        mode = self.config.mode
        if mode == "least_transfer":
            return (off, transfers, meters)
        if mode == "comprehensive":
            return (off, meters + COMPOSITE_TRANSFER_WEIGHT * transfers)
        return (off, meters)

    def _run(self) -> None:
        cfg = self.config
        max_t = cfg.max_transfers
        preferred: Set[str] = set(cfg.preferred_lines)

        def make_state(node: int, line: Optional[str], nt: int) -> State:
            # Transfer count is part of the state only when it is bounded.
            return (node, line, nt if max_t is not None else 0)

        start: State = make_state(self.source, None, 0)
        # label: state -> (key, meters, transfers, off_preference_edges)
        labels: Dict[State, Tuple[Tuple[float, ...], float, int, int]] = {
            start: (self._key(0, 0, 0.0), 0.0, 0, 0)
        }
        pq = MinPQ()
        pq.insert(labels[start][0], start)
        done: Set[State] = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in done:
                continue
            done.add(state)
            _, meters, transfers, off = labels[state]
            node, line, _ = state

            if node not in self._best_state:
                self._best_state[node] = state
                self.dist_to[node] = meters
                self._transfers_to[node] = transfers

            for edge in self.graph.adj(node):
                nxt = edge.other(node)
                switch = line is not None and edge.line != line
                nt = transfers + (1 if switch else 0)
                if max_t is not None and nt > max_t:
                    continue
                nstate = make_state(nxt, edge.line, nt)
                if nstate in done:
                    continue
                nm = meters + edge.distance
                noff = off + (1 if preferred and edge.line not in preferred else 0)
                nkey = self._key(noff, nt, nm)
                old = labels.get(nstate)
                if old is None or nkey < old[0]:
                    labels[nstate] = (nkey, nm, nt, noff)
                    self._parent[nstate] = (state, edge)
                    pq.insert(nkey, nstate)

    def has_path_to(self, target: int) -> bool:
        """Return True if ``target`` is reachable from the source."""
        return target in self._best_state

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return the station numbers and edges of the path to ``target``.

        Returns ``([], [])`` if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        nodes: List[int] = [state[0]]
        edges: List[Edge] = []
        while state in self._parent:
            prev, edge = self._parent[state]
            edges.append(edge)
            nodes.append(prev[0])
            state = prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line transfers on the path to ``target``."""
        return self._transfers_to.get(target, 0)


@dataclass
class Route:
    """Result of a path query, in station-name form."""

    start: str
    end: str
    mode: str
    station_names: List[str]
    edges: List[Edge] = field(default_factory=list)
    distance_m: int = 0
    transfer_count: int = 0
    transfer_stations: List[Dict[str, str]] = field(default_factory=list)
    lines: List[str] = field(default_factory=list)


def _find_transfers(names: List[str], edges: List[Edge]) -> List[Dict[str, str]]:
    """Identify transfer stations along a path."""
    transfers: List[Dict[str, str]] = []
    for i in range(1, len(edges)):
        if edges[i - 1].line != edges[i].line:
            transfers.append({
                "station": names[i],
                "from_line": edges[i - 1].line,
                "to_line": edges[i].line,
            })
    return transfers


def plan_route(network: SubwayNetwork, start_name: str, end_name: str,
               config: Optional[PathfindingConfig] = None) -> Route:
    """Compute the best route between two stations.

    Raises:
        ValueError: If a station name is unknown.
        PathNotFoundError: If no route satisfies the constraints.
    """
    cfg = config or PathfindingConfig()
    if not network.has_station(start_name):
        raise ValueError(f"unknown station '{start_name}'")
    if not network.has_station(end_name):
        raise ValueError(f"unknown station '{end_name}'")

    src = network.number_of(start_name)
    dst = network.number_of(end_name)
    sp = ShortestPath(network.graph, src, cfg)
    if not sp.has_path_to(dst):
        constraint = ""
        if cfg.max_transfers is not None:
            constraint = f" within {cfg.max_transfers} transfer(s)"
        raise PathNotFoundError(
            f"no route found from '{start_name}' to '{end_name}'{constraint}")

    node_numbers, edges = sp.path_with_edges(dst)
    names = [network.name_of(n) for n in node_numbers]
    distance = sum(edge.distance for edge in edges)
    transfer_stations = _find_transfers(names, edges)

    lines: List[str] = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    return Route(
        start=start_name,
        end=end_name,
        mode=cfg.mode,
        station_names=names,
        edges=edges,
        distance_m=int(distance),
        transfer_count=len(transfer_stations),
        transfer_stations=transfer_stations,
        lines=lines,
    )
