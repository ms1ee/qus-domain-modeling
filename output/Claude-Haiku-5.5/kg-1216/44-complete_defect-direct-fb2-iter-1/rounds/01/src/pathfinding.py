"""Shortest path computation using Dijkstra's algorithm.

The search runs over labelled states. When a maximum transfer limit is set,
a state is (station, arrival line, transfers so far) so that the limit can be
enforced exactly. Without a limit, the transfer count is not part of the state
key: for every query mode the cost is additive and ordered lexicographically,
so the cheapest state per (station, arrival line) is always the best one. This
keeps the state space at O(E) and the search fast.

Query modes:

  * shortest_distance : minimise total distance in meters
  * least_transfer    : minimise transfers first, then distance
  * comprehensive     : minimise distance plus a penalty per transfer

Line preferences are a secondary tie-breaking criterion so that the distance
of shortest_distance queries is never increased by a preference.
"""

from errors import PathfindingError, PathNotFoundError  # noqa: F401 (re-export)
from min_pq import MinPQ
from models import Edge  # noqa: F401 (type reference for callers)

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance cost (meters) of one transfer in comprehensive mode.
TRANSFER_PENALTY_M = 500.0


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: List of preferred line names (empty means no preference).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise PathfindingError(
                f"unknown query mode '{mode}', expected one of: {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise PathfindingError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise PathfindingError("max_transfers must not be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []

    def is_preferred(self, line):
        """Return True if the line is preferred (always True without preferences)."""
        return not self.preferred_lines or line in self.preferred_lines

    def __repr__(self):
        return (f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
                f"preferred_lines={self.preferred_lines!r})")


class ShortestPath:
    """Dijkstra-based search from a single source station.

    Attributes:
        dist_to: dict mapping reachable station number -> travelled distance (m)
            along the best path found to it.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise PathfindingError(f"station number {source} is not in the network")
        self._graph = graph
        self._source = source
        self._config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._best_state = {}   # station number -> index of its best state
        # Each state: (vertex, line, transfers, distance, nonpreferred, parent, edge)
        self._states = []
        self._search()

    # ----- internal helpers -----

    def _new_state(self, vertex, line, transfers, distance, nonpref, parent, edge):
        self._states.append((vertex, line, transfers, distance, nonpref, parent, edge))
        return len(self._states) - 1

    def _make_key(self, distance, transfers, nonpref):
        """Build the priority tuple for a state according to the query mode."""
        mode = self._config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, distance, nonpref)
        if mode == MODE_COMPREHENSIVE:
            return (distance + TRANSFER_PENALTY_M * transfers, nonpref)
        return (distance, nonpref)

    def _state_key(self, vertex, line, transfers):
        """Return the dictionary key identifying a search state."""
        if self._config.max_transfers is None:
            return (vertex, line)
        return (vertex, line, transfers)

    def _search(self):
        """Run Dijkstra's algorithm over labelled station states."""
        config = self._config
        max_transfers = config.max_transfers
        pq = MinPQ()
        best_seen = {}

        start_sid = self._new_state(self._source, None, 0, 0.0, 0, -1, None)
        start_key = self._make_key(0.0, 0, 0)
        best_seen[self._state_key(self._source, None, 0)] = start_key
        pq.insert(start_key, start_sid)

        while not pq.is_empty():
            key, sid = pq.del_min()
            vertex, line, transfers, distance, nonpref, _, _ = self._states[sid]

            # Skip stale queue entries superseded by a better key.
            if best_seen.get(self._state_key(vertex, line, transfers)) != key:
                continue

            # The first state popped for a station carries its optimal cost.
            if vertex not in self.dist_to:
                self.dist_to[vertex] = distance
                self._best_state[vertex] = sid

            for edge in self._graph.adj(vertex):
                nxt = edge.other_end(vertex)
                if line is None or line == edge.line:
                    new_transfers = transfers
                else:
                    new_transfers = transfers + 1
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                new_distance = distance + edge.weight
                new_nonpref = nonpref + (0 if config.is_preferred(edge.line) else 1)
                new_key = self._make_key(new_distance, new_transfers, new_nonpref)
                state_key = self._state_key(nxt, edge.line, new_transfers)

                old_key = best_seen.get(state_key)
                if old_key is not None and old_key <= new_key:
                    continue
                best_seen[state_key] = new_key
                new_sid = self._new_state(nxt, edge.line, new_transfers,
                                          new_distance, new_nonpref, sid, edge)
                pq.insert(new_key, new_sid)

    # ----- public API -----

    def has_path_to(self, target):
        """Return True if target station is reachable under the configuration."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the complete path from the source to target.

        Returns:
            (list of station numbers from source to target,
             list of Edge objects traversed in order)

        Raises:
            PathfindingError: If target is unreachable.
        """
        if target not in self._best_state:
            raise PathfindingError(f"no path to station number {target}")
        sid = self._best_state[target]
        vertices = []
        edges = []
        while sid != -1:
            vertex, _, _, _, _, parent, edge = self._states[sid]
            vertices.append(vertex)
            if edge is not None:
                edges.append(edge)
            sid = parent
        vertices.reverse()
        edges.reverse()
        return vertices, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the best path to target.

        Raises:
            PathfindingError: If target is unreachable.
        """
        if target not in self._best_state:
            raise PathfindingError(f"no path to station number {target}")
        return self._states[self._best_state[target]][2]
