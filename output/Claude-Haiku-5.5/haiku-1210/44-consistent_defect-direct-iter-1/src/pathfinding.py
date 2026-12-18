"""Path computation over the subway graph using Dijkstra's algorithm.

Three query modes are supported:

* ``shortest_distance`` - minimise the total distance in meters.
* ``least_transfer``    - minimise the number of line transfers, using total
  distance as a tie-breaker.
* ``comprehensive``     - minimise a composite score equal to the distance
  plus ``TRANSFER_PENALTY_METERS`` for every transfer.

Because the transfer count depends on the line used to arrive at a station,
the search runs over ``(station, line)`` states. An optional maximum transfer
limit prunes states, and an optional line preference adds a cost penalty to
edges that do not belong to a preferred line.
"""

import itertools

from errors import NoPathError
from minpq import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

#: Composite-score cost of one transfer, expressed in meters
#: (roughly 5 minutes of travel at 1.5 minutes per kilometer).
TRANSFER_PENALTY_METERS = 3000.0

#: Extra cost added to each edge that is not on a preferred line.
PREFERENCE_PENALTY_METERS = 500.0


class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum number of transfers allowed, or None.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []

    def __repr__(self):
        return (
            f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
            f"preferred_lines={self.preferred_lines!r})"
        )


class _Label:
    """A search label for one ``(station, line)`` state."""

    __slots__ = ("station", "line", "distance", "transfers", "penalty", "key", "prev", "edge")

    def __init__(self, station, line, distance, transfers, penalty, prev, edge):
        self.station = station
        self.line = line
        self.distance = distance
        self.transfers = transfers
        self.penalty = penalty
        self.key = None
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Single-source optimal path search.

    Args:
        graph: A ``models.Graph`` instance.
        source: Station number of the origin.
        config: Optional :class:`PathfindingConfig`.

    Attributes:
        dist_to: Mapping station number -> total distance (meters) of the
            chosen path to that station.
        edge_to: Mapping station number -> last edge of the chosen path.
        transfers_to: Mapping station number -> number of transfers on the
            chosen path.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_node(source):
            raise NoPathError(f"unknown source station number {source}")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self.edge_to = {}
        self.transfers_to = {}
        self._best = {}
        self._compute()

    # ----- public API --------------------------------------------------------
    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the current config."""
        return target in self._best

    def path_with_edges(self, target):
        """Return the station sequence and edge sequence from source to target.

        Returns:
            tuple: ``(stations, edges)`` where ``stations`` is a list of station
            numbers starting at the source and ending at ``target``, and
            ``edges`` is the list of traversed edges (one fewer than stations).

        Raises:
            NoPathError: If ``target`` cannot be reached.
        """
        label = self._label_for(target)
        stations = []
        edges = []
        current = label
        while current.prev is not None:
            stations.append(current.station)
            edges.append(current.edge)
            current = current.prev
        stations.append(current.station)
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line transfers on the path to ``target``."""
        return self._label_for(target).transfers

    # ----- internals ---------------------------------------------------------
    def _label_for(self, target):
        label = self._best.get(target)
        if label is None:
            raise NoPathError(f"no path from station {self.source} to station {target}")
        return label

    def _make_key(self, distance, transfers, penalty):
        """Build the comparable cost key for a label according to the mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, distance + penalty)
        if mode == MODE_COMPREHENSIVE:
            score = distance + penalty + transfers * TRANSFER_PENALTY_METERS
            return (score, transfers)
        return (distance + penalty, transfers)

    def _compute(self):
        """Run Dijkstra's algorithm over (station, line) states."""
        counter = itertools.count()
        pq = MinPQ()
        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        labels = {}
        start = _Label(self.source, None, 0, 0, 0.0, None, None)
        start.key = self._make_key(0, 0, 0.0)
        labels[(self.source, None)] = start
        pq.insert((start.key, next(counter), start))

        settled = set()
        while not pq.is_empty():
            _, _, label = pq.del_min()
            state = (label.station, label.line)
            if state in settled:
                continue
            settled.add(state)

            # The first settled label of a station has the minimum key for it.
            if label.station not in self._best:
                self._best[label.station] = label

            for edge in self.graph.adj(label.station):
                transfers = label.transfers
                if label.line is not None and edge.line != label.line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue

                target_state = (edge.dest, edge.line)
                if target_state in settled:
                    continue

                penalty = label.penalty
                if preferred and edge.line not in preferred:
                    penalty += PREFERENCE_PENALTY_METERS
                distance = label.distance + edge.weight

                candidate = _Label(edge.dest, edge.line, distance, transfers, penalty, label, edge)
                candidate.key = self._make_key(distance, transfers, penalty)
                current = labels.get(target_state)
                if current is None or candidate.key < current.key:
                    labels[target_state] = candidate
                    pq.insert((candidate.key, next(counter), candidate))

        for station, label in self._best.items():
            self.dist_to[station] = label.distance
            self.edge_to[station] = label.edge
            self.transfers_to[station] = label.transfers
