"""Grid-based path planning for the 800x800 street map.

The map has 100-unit cells. Points whose coordinates are both multiples of
100 are lattice points (restaurants, customers and street intersections).
Points with ``x % 100 == 0`` or ``y % 100 == 0`` lie on a street. Routes
travel along streets with axis-aligned segments and turn at right angles at
lattice points. A point that lies on no street (such as a cell centre) first
moves axis-aligned to the nearest street before the street route begins.
"""

import heapq

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE  # 8 cells per axis


def _measure(sequence):
    """Compute the Manhattan length and waypoints of a point sequence.

    Args:
        sequence: List of ``(x, y)`` points whose first element is the start.

    Returns:
        A tuple ``(length, waypoints)`` where ``waypoints`` excludes the start
        and contains no consecutive duplicates.
    """
    length = 0
    waypoints = []
    previous = sequence[0]
    for point in sequence[1:]:
        if point == previous:
            continue
        length += abs(point[0] - previous[0]) + abs(point[1] - previous[1])
        waypoints.append(point)
        previous = point
    return length, waypoints


class PathPlanner:
    """Computes street-following routes between two map points.

    The planner is stateless; instances can be created freely.
    """

    @staticmethod
    def snap(value):
        """Snap a coordinate to the nearest multiple of 100 within 0-800.

        Args:
            value: Integer coordinate.

        Returns:
            The adjusted coordinate, a lattice value in ``[0, 800]``.
        """
        snapped = int(round(int(value) / CELL_SIZE)) * CELL_SIZE
        return min(MAP_SIZE, max(0, snapped))

    @staticmethod
    def is_lattice(x, y):
        """Return True when ``(x, y)`` is a restaurant/customer/intersection point."""
        return x % CELL_SIZE == 0 and y % CELL_SIZE == 0

    @staticmethod
    def is_road(x, y):
        """Return True when ``(x, y)`` lies on a street (grid line)."""
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    def plan(self, start, goal):
        """Plan a route from ``start`` to ``goal``.

        Args:
            start: ``(x, y)`` starting point.
            goal: ``(x, y)`` destination point.

        Returns:
            List of ``(x, y)`` waypoints (excluding ``start``). Consecutive
            points are connected by axis-aligned segments.

        Raises:
            ValueError: If a point is out of the map range.
        """
        return self._solve(start, goal)[1]

    def path_length(self, start, goal):
        """Return the street-following distance between two points.

        Args:
            start: ``(x, y)`` starting point.
            goal: ``(x, y)`` destination point.

        Returns:
            Integer travel distance in map units.
        """
        return self._solve(start, goal)[0]

    def _solve(self, start, goal):
        """Find the shortest route and return ``(length, waypoints)``.

        Off-street endpoints are connected to the street network through each
        of their axis-aligned access points, and the best combination wins.
        """
        start = self._check_point(start)
        goal = self._check_point(goal)
        if start == goal:
            return 0, []

        best = None
        for s_point, _ in self._access_points(start):
            for g_point, _ in self._access_points(goal):
                _, road_waypoints = self._solve_road(s_point, g_point)
                length, waypoints = _measure([start, s_point] + road_waypoints + [goal])
                if best is None or length < best[0]:
                    best = (length, waypoints)
        return best

    def _solve_road(self, start, goal):
        """Shortest route between two street points.

        Returns:
            ``(length, waypoints)``; waypoints end at ``goal`` and exclude ``start``.
        """
        if start == goal:
            return 0, []

        candidates = []

        # Special case: directly above/below or left/right on the same street.
        same_column = start[0] == goal[0] and start[0] % CELL_SIZE == 0
        same_row = start[1] == goal[1] and start[1] % CELL_SIZE == 0
        if same_column or same_row:
            candidates.append(_measure([start, goal]))

        sources = self._entry_points(start)
        targets = self._entry_points(goal)
        if sources and targets:
            dist, prev = self._dijkstra(sources)
            best = None
            for node, exit_cost in targets:
                if node in dist:
                    total = dist[node] + exit_cost
                    if best is None or total < best[0]:
                        best = (total, node)
            if best is not None:
                node = best[1]
                nodes = []
                current = node
                while current is not None:
                    nodes.append(current)
                    current = prev[current]
                nodes.reverse()
                candidates.append(_measure([start] + nodes + [goal]))

        if not candidates:
            raise ValueError(f"No route between {start} and {goal}")
        return min(candidates, key=lambda item: item[0])

    @staticmethod
    def _check_point(point):
        """Validate and normalise a map point."""
        x, y = int(point[0]), int(point[1])
        if not (0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE):
            raise ValueError(f"Point ({x}, {y}) is outside the 0-{MAP_SIZE} map range")
        return x, y

    @staticmethod
    def _access_points(point):
        """Return street points reachable by one axis-aligned move.

        A point already on a street is its own access point. A point on no
        street (for example a cell centre) can reach the four surrounding
        street lines.

        Returns:
            List of ``(street_point, cost)`` tuples.
        """
        x, y = point
        if x % CELL_SIZE == 0 or y % CELL_SIZE == 0:
            return [((x, y), 0)]
        low_x = (x // CELL_SIZE) * CELL_SIZE
        high_x = low_x + CELL_SIZE
        low_y = (y // CELL_SIZE) * CELL_SIZE
        high_y = low_y + CELL_SIZE
        return [
            ((low_x, y), x - low_x),
            ((high_x, y), high_x - x),
            ((x, low_y), y - low_y),
            ((x, high_y), high_y - y),
        ]

    @staticmethod
    def _entry_points(point):
        """Return the lattice nodes a street point can reach directly.

        Returns:
            List of ``(node, cost)`` tuples. Empty when the point is off-street.
        """
        x, y = point
        if x % CELL_SIZE == 0 and y % CELL_SIZE == 0:
            return [((x, y), 0)]
        if x % CELL_SIZE == 0:
            low = (y // CELL_SIZE) * CELL_SIZE
            high = low + CELL_SIZE
            return [((x, low), y - low), ((x, high), high - y)]
        if y % CELL_SIZE == 0:
            low = (x // CELL_SIZE) * CELL_SIZE
            high = low + CELL_SIZE
            return [((low, y), x - low), ((high, y), high - x)]
        return []

    @staticmethod
    def _dijkstra(sources):
        """Run multi-source Dijkstra over the 9x9 lattice of intersections.

        Args:
            sources: List of ``(node, initial_cost)`` tuples.

        Returns:
            Tuple ``(dist, prev)`` of dictionaries keyed by lattice node.
        """
        dist = {}
        prev = {}
        heap = []
        for node, cost in sources:
            if cost < dist.get(node, float("inf")):
                dist[node] = cost
                prev[node] = None
                heapq.heappush(heap, (cost, node))
        while heap:
            cost, node = heapq.heappop(heap)
            if cost > dist.get(node, float("inf")):
                continue
            x, y = node
            for nx, ny in ((x + CELL_SIZE, y), (x - CELL_SIZE, y),
                           (x, y + CELL_SIZE), (x, y - CELL_SIZE)):
                if 0 <= nx <= MAP_SIZE and 0 <= ny <= MAP_SIZE:
                    new_cost = cost + CELL_SIZE
                    if new_cost < dist.get((nx, ny), float("inf")):
                        dist[(nx, ny)] = new_cost
                        prev[(nx, ny)] = node
                        heapq.heappush(heap, (new_cost, (nx, ny)))
        return dist, prev
