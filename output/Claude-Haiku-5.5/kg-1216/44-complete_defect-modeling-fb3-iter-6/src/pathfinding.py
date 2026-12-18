"""Path calculation: Dijkstra's shortest path with a binary-heap priority queue.

The search runs over states (station, arrival line). Tracking the arrival line
lets the algorithm count line changes (transfers) exactly, enforce the maximum
transfer limit, and apply line preferences.

Search keys per mode:
    shortest_distance : effective distance
    least_transfer    : (transfers, effective distance)
    comprehensive     : effective distance + transfer_penalty * transfers

The effective distance equals the real travel distance plus a penalty for each
edge that is not on a preferred line. Reported distances are always real distances.
"""

from __future__ import annotations

from min_pq import MinPQ
from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

DEFAULT_TRANSFER_PENALTY_M = 500.0
DEFAULT_PREFERENCE_PENALTY_M = 200.0


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum allowed transfers, or None for no limit.
        preferred_lines: lines to prefer; edges on other lines are penalized.
        transfer_penalty: meters added per transfer in comprehensive mode.
        preference_penalty: meters added per non-preferred edge when preferences are set.
    """

    def __init__(self, mode: str = MODE_SHORTEST_DISTANCE, max_transfers: int | None = None,
                 preferred_lines: list[str] | None = None,
                 transfer_penalty: float = DEFAULT_TRANSFER_PENALTY_M,
                 preference_penalty: float = DEFAULT_PREFERENCE_PENALTY_M) -> None:
        if mode not in VALID_MODES:
            raise ValueError(
                f"unsupported mode '{mode}'; expected one of {', '.join(VALID_MODES)}"
            )
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) \
                    or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: list[str] = list(preferred_lines or [])
        self.transfer_penalty = float(transfer_penalty)
        self.preference_penalty = float(preference_penalty)


class _Label:
    """Best known information for one search state."""

    __slots__ = ("key", "distance", "effective", "transfers", "prev", "edge")

    def __init__(self, key, distance, effective, transfers, prev, edge) -> None:
        self.key = key
        self.distance = distance
        self.effective = effective
        self.transfers = transfers
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Computes optimal paths from a source station to every reachable station.

    Attributes:
        dist_to: station number -> real travel distance (meters) of the chosen route.
    """

    def __init__(self, graph: Graph, source: str, config: PathfindingConfig | None = None) -> None:
        if not graph.has_vertex(source):
            raise ValueError(f"unknown source station number: {source!r}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to: dict[str, float] = {}
        self.transfers_to: dict[str, int] = {}
        self._labels: dict[tuple, _Label] = {}
        self._best_state: dict[str, tuple] = {}
        self._run()

    # ------------------------------------------------------------ search core
    def _key(self, effective: float, transfers: int) -> tuple:
        """Build the comparison key for a label according to the query mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, effective)
        if mode == MODE_COMPREHENSIVE:
            return (effective + self.config.transfer_penalty * transfers,)
        return (effective,)

    def _run(self) -> None:
        """Dijkstra's algorithm over (station, arrival line) states."""
        start_state = (self.source, None)
        start_label = _Label(self._key(0.0, 0), 0.0, 0.0, 0, None, None)
        self._labels[start_state] = start_label

        pq = MinPQ()
        pq.insert(start_label.key, start_state)
        settled: set[tuple] = set()
        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            node, arrival_line = state
            label = self._labels[state]

            for edge in self.graph.adjacent(node):
                nxt = edge.other(node)
                transfers = label.transfers
                if arrival_line is not None and edge.line != arrival_line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue

                next_state = (nxt, edge.line)
                if next_state in settled:
                    continue

                penalty = 0.0
                if preferred and edge.line not in preferred:
                    penalty = self.config.preference_penalty
                distance = label.distance + edge.weight
                effective = label.effective + edge.weight + penalty
                key = self._key(effective, transfers)

                existing = self._labels.get(next_state)
                if existing is None or key < existing.key:
                    self._labels[next_state] = _Label(
                        key, distance, effective, transfers, state, edge
                    )
                    pq.insert(key, next_state)

        self._select_best_states()

    def _select_best_states(self) -> None:
        """Pick the best arrival state for each station and fill the result maps."""
        best: dict[str, tuple] = {}
        for state, label in self._labels.items():
            node = state[0]
            current = best.get(node)
            if current is None or label.key < self._labels[current].key:
                best[node] = state
        best[self.source] = (self.source, None)
        self._best_state = best
        for node, state in best.items():
            label = self._labels[state]
            self.dist_to[node] = label.distance
            self.transfers_to[node] = label.transfers

    # ---------------------------------------------------------- public query
    def has_path(self, target: str) -> bool:
        """Return True if the target station is reachable from the source."""
        return target in self._best_state

    def path_with_edges(self, target: str) -> tuple[list[str], list[Edge]]:
        """Return (station numbers from source to target, edges along the path).

        If the target is unreachable, returns ([], []).
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        nodes: list[str] = []
        edges: list[Edge] = []
        while True:
            label = self._labels[state]
            nodes.append(state[0])
            if label.prev is None:
                break
            edges.append(label.edge)
            state = label.prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: str) -> int:
        """Number of line changes on the chosen path to target, or -1 if unreachable."""
        if target not in self.transfers_to:
            return -1
        return self.transfers_to[target]
