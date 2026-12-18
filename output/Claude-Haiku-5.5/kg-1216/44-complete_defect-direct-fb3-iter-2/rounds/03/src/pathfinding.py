"""Path calculation: priority queue, path configuration and Dijkstra search.

The search runs over states (station number, arrival line, transfer count).
Changing lines at a station (a transfer station) adds a transfer, which lets
the algorithm honour --max_transfers and --line_preference and optimise the
selected mode.
"""

import heapq
import itertools
import math


MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Cost added per line change, in "meters equivalent".
# least_transfer: a transfer outweighs any realistic distance, so the path
# with fewest transfers wins and distance only breaks ties.
# comprehensive: each transfer is worth about 1 km of extra travel.
TRANSFER_PENALTY = {
    MODE_SHORTEST_DISTANCE: 0.0,
    MODE_LEAST_TRANSFER: 1e9,
    MODE_COMPREHENSIVE: 1000.0,
}

# Extra cost for riding a line that is not in the preferred list.
NON_PREFERRED_LINE_PENALTY = 500.0


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum allowed transfers, or None for no limit.
        preferred_lines: list of line names that are preferred.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])

    def __repr__(self):
        return (f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
                f"preferred_lines={self.preferred_lines!r})")


class MinPQ:
    """Min priority queue implemented on top of a binary heap.

    Insertion and removal cost O(log n). Ties are broken by insertion order,
    so items themselves never need to be comparable.
    """

    def __init__(self):
        self._heap = []
        self._seq = itertools.count()

    def insert(self, priority, item):
        heapq.heappush(self._heap, (priority, next(self._seq), item))

    def del_min(self):
        """Remove and return a (priority, item) pair with the smallest priority."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        priority, _, item = heapq.heappop(self._heap)
        return priority, item

    def min_priority(self):
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self):
        return not self._heap

    def __len__(self):
        return len(self._heap)


class ShortestPath:
    """Dijkstra-based path search from a source station.

    Attributes:
        dist_to: dict station number -> physical distance in meters of the
            selected path from the source (only reachable stations).
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"source station {source} is not part of the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._transfers_to = {}
        self._best_state = {}
        self._edge_to = {}
        self._run()

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line, transfers) states."""
        cfg = self.config
        limited = cfg.max_transfers is not None
        preferred = set(cfg.preferred_lines)
        transfer_penalty = TRANSFER_PENALTY[cfg.mode]

        start = (self.source, None, 0)
        cost = {start: 0.0}     # optimisation cost (with penalties)
        phys = {start: 0.0}     # physical distance of the chosen path
        trans = {start: 0}      # number of transfers of the chosen path
        edge_to = {}            # state -> (previous state, edge used)

        pq = MinPQ()
        pq.insert(0.0, start)
        while not pq.is_empty():
            current_cost, state = pq.del_min()
            if current_cost > cost[state]:
                continue  # stale queue entry
            node, line, _ = state
            current_transfers = trans[state]
            for edge in self.graph.adj(node):
                nxt = edge.other(node)
                if nxt == node:
                    continue
                changed = line is not None and edge.line != line
                new_transfers = current_transfers + (1 if changed else 0)
                if limited and new_transfers > cfg.max_transfers:
                    continue
                step = edge.weight
                if changed:
                    step += transfer_penalty
                if preferred and edge.line not in preferred:
                    step += NON_PREFERRED_LINE_PENALTY
                new_cost = current_cost + step
                next_state = (nxt, edge.line, new_transfers if limited else 0)
                if new_cost < cost.get(next_state, math.inf):
                    cost[next_state] = new_cost
                    phys[next_state] = phys[state] + edge.weight
                    trans[next_state] = new_transfers
                    edge_to[next_state] = (state, edge)
                    pq.insert(new_cost, next_state)

        # Select the best state for every reachable station.
        best = {}
        for state, state_cost in cost.items():
            node = state[0]
            if node not in best or state_cost < best[node][0]:
                best[node] = (state_cost, state)
        self._best_state = {node: state for node, (_, state) in best.items()}
        for node, state in self._best_state.items():
            self.dist_to[node] = phys[state]
            self._transfers_to[node] = trans[state]
        self._edge_to = edge_to

    def has_path_to(self, target):
        """Return True if *target* is reachable under the configuration."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the path from the source to *target*.

        Returns:
            (stations, edges): stations is the list of station numbers from
            source to target inclusive; edges is the list of Edge objects
            between consecutive stations. Both are empty lists when the
            target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        nodes = [target]
        edges = []
        while state in self._edge_to:
            previous, edge = self._edge_to[state]
            edges.append(edge)
            nodes.append(previous[0])
            state = previous
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the selected path to *target*."""
        return self._transfers_to.get(target, 0)
