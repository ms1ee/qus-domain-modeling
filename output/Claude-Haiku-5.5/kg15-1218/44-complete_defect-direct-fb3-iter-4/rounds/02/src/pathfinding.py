"""Shortest-path computation for the subway network.

Dijkstra's algorithm runs over states ``(station_number, arriving_line)`` so
that transfers (line changes) can be counted exactly and constrained by the
maximum-transfer limit. The priority queue is a binary heap (``heapq``),
giving O((V+E) log V) behaviour.
"""

import heapq
import itertools

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance (meters) charged per transfer in comprehensive mode.
TRANSFER_PENALTY_METERS = 500.0
# Penalty (meters) charged for riding an edge that is not on a preferred line.
PREFERENCE_PENALTY_METERS = 1000.0


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: List of preferred line names (empty means no preference).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])

    def is_preferred(self, line):
        """Return True if riding ``line`` carries no preference penalty."""
        return not self.preferred_lines or line in self.preferred_lines


class MinPQ:
    """Min priority queue implemented on top of a binary heap."""

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()  # tie-breaker so items are never compared

    def insert(self, key, item):
        """Insert ``item`` with priority ``key``."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def del_min(self):
        """Remove and return a ``(key, item)`` pair with the smallest key."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    def __len__(self):
        return len(self._heap)


class ShortestPath:
    """Single-source shortest paths using Dijkstra's algorithm.

    Attributes:
        dist_to: dict mapping reachable station number -> actual travelled
            distance in meters along the optimal path to that station.
    """

    def __init__(self, graph, source, config=None):
        """Run the search from ``source``.

        Args:
            graph: A models.Graph instance.
            source: Station number of the starting station.
            config: Optional PathfindingConfig (defaults to shortest distance).

        Raises:
            ValueError: If the source is not a vertex of the graph.
        """
        if not graph.has_vertex(source):
            raise ValueError(f"source {source!r} is not a vertex of the graph")
        self._graph = graph
        self._source = source
        self._config = config or PathfindingConfig()

        self.dist_to = {}
        self._cost = {}        # state -> comparable cost tuple
        self._effective = {}   # state -> distance plus penalties
        self._distance = {}    # state -> actual distance
        self._transfers = {}   # state -> transfers so far
        self._edge_to = {}     # state -> (previous_state, Edge)
        self._states_by_node = {}  # station number -> list of states
        self._best_state = {}  # station number -> best final state

        self._run()

    def _cost_for(self, effective, transfers):
        """Build the cost tuple used for ordering according to the query mode."""
        mode = self._config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            return (effective,)
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, effective)
        # comprehensive: distance plus a penalty per transfer
        return (effective + TRANSFER_PENALTY_METERS * transfers,)

    def _update_state(self, state, cost, effective, distance, transfers):
        """Store the data of a state, registering it under its station on first sight."""
        if state not in self._cost:
            self._states_by_node.setdefault(state[0], []).append(state)
        self._cost[state] = cost
        self._effective[state] = effective
        self._distance[state] = distance
        self._transfers[state] = transfers

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line) states."""
        cfg = self._config
        start = (self._source, None)
        self._update_state(start, self._cost_for(0.0, 0), 0.0, 0, 0)

        pq = MinPQ()
        pq.insert(self._cost[start], start)

        while not pq.is_empty():
            cost, state = pq.del_min()
            if cost != self._cost[state]:
                continue  # stale queue entry
            node, line_in = state
            effective = self._effective[state]
            distance = self._distance[state]
            transfers = self._transfers[state]

            for edge in self._graph.neighbors(node):
                nxt = edge.other(node)
                new_transfers = transfers
                if line_in is not None and edge.line != line_in:
                    new_transfers += 1
                if cfg.max_transfers is not None and new_transfers > cfg.max_transfers:
                    continue

                penalty = 0.0 if cfg.is_preferred(edge.line) else PREFERENCE_PENALTY_METERS
                new_effective = effective + edge.distance + penalty
                new_distance = distance + edge.distance
                new_cost = self._cost_for(new_effective, new_transfers)

                new_state = (nxt, edge.line)
                old_cost = self._cost.get(new_state)
                if old_cost is None or new_cost < old_cost:
                    self._update_state(new_state, new_cost, new_effective,
                                       new_distance, new_transfers)
                    self._edge_to[new_state] = (state, edge)
                    pq.insert(new_cost, new_state)

        # Select the best final state of every reached station.
        for node, states in self._states_by_node.items():
            best = min(states, key=lambda s: self._cost[s])
            self._best_state[node] = best
            self.dist_to[node] = self._distance[best]

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the current constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the station sequence and edges of the optimal path to ``target``.

        Returns:
            tuple: (list of station numbers from source to target, list of Edge objects).
            Both lists are empty if the target is unreachable. For target equal to
            the source, the node list contains only the source and the edge list is empty.
        """
        if not self.has_path_to(target):
            return [], []
        state = self._best_state[target]
        nodes = [target]
        edges = []
        while state in self._edge_to:
            prev_state, edge = self._edge_to[state]
            edges.append(edge)
            nodes.append(prev_state[0])
            state = prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the optimal path to ``target``.

        Returns 0 if the target is unreachable or equal to the source.
        """
        if not self.has_path_to(target):
            return 0
        _, edges = self.path_with_edges(target)
        return sum(1 for prev, nxt in zip(edges, edges[1:]) if prev.line != nxt.line)

    def transfer_stations(self, target):
        """Return transfer points on the optimal path to ``target``.

        Returns:
            list[tuple]: (station_number, line_arriving, line_departing) per transfer.
        """
        nodes, edges = self.path_with_edges(target)
        result = []
        for i in range(1, len(edges)):
            if edges[i - 1].line != edges[i].line:
                result.append((nodes[i], edges[i - 1].line, edges[i].line))
        return result
