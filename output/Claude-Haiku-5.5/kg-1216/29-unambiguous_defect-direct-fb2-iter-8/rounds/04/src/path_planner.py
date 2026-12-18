"""Grid-based path planning for riders on the 800x800 street map.

The map is an 8x8 grid of 100x100 cells (9x9 intersections). Points whose
coordinates are both multiples of 100 are intersections (restaurant and
customer locations); they are snapped onto them. Every other point on a
street (at least one coordinate a multiple of 100) is a road point. Riders
only travel along streets with horizontal or vertical moves.
"""

from collections import deque

MAP_SIZE = 800
CELL_SIZE = 100


def _line(start, end):
    """Return the unit steps from ``start`` (exclusive) to ``end`` (inclusive).

    The two points must share an x or a y coordinate. When they do not, the
    function still terminates by moving along x first, then y.

    Args:
        start: (x, y) starting point, not included in the result.
        end: (x, y) ending point, included in the result.

    Returns:
        List of (x, y) tuples, one per unit of travel.
    """
    x, y = start
    ex, ey = end
    points = []
    while (x, y) != (ex, ey):
        if x != ex:
            x += 1 if ex > x else -1
        else:
            y += 1 if ey > y else -1
        points.append((x, y))
    return points


class PathPlanner:
    """Plans street-constrained routes on the grid map.

    Routes are computed as a shortest path over the intersection graph
    (breadth-first search, Manhattan metric), then expanded to unit steps.
    Special cases handled explicitly:
        * target directly above/below (same x) or left/right (same y):
          a straight run along that street;
        * start in the middle of a street block: the rider may leave via
          either end of the street segment it is on.
    """

    def __init__(self):
        """Build the intersection adjacency graph and spawn candidates."""
        self.intersections = [
            (x, y)
            for x in range(0, MAP_SIZE + 1, CELL_SIZE)
            for y in range(0, MAP_SIZE + 1, CELL_SIZE)
        ]
        # Road points that are not restaurant/customer locations: the
        # midpoints of vertical street segments (x multiple of 100, y = n*100+50).
        self.spawn_candidates = [
            (x, y + CELL_SIZE // 2)
            for (x, y) in self.intersections
            if y < MAP_SIZE
        ]
        self._neighbors = {}
        for (x, y) in self.intersections:
            nbrs = []
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx * CELL_SIZE, y + dy * CELL_SIZE
                if self.in_bounds(nx, ny):
                    nbrs.append((nx, ny))
            self._neighbors[(x, y)] = nbrs

    @staticmethod
    def in_bounds(x, y):
        """Return True when (x, y) lies inside the 0-800 map."""
        return 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE

    @staticmethod
    def is_intersection(x, y):
        """Return True when (x, y) is a restaurant/customer intersection."""
        return (PathPlanner.in_bounds(x, y)
                and x % CELL_SIZE == 0 and y % CELL_SIZE == 0)

    @staticmethod
    def is_on_road(x, y):
        """Return True when (x, y) lies on a street (a grid line)."""
        return (PathPlanner.in_bounds(x, y)
                and (x % CELL_SIZE == 0 or y % CELL_SIZE == 0))

    @staticmethod
    def _nearest_multiple(value):
        """Round a coordinate to the nearest multiple of the cell size."""
        return min(MAP_SIZE, ((value + CELL_SIZE // 2) // CELL_SIZE) * CELL_SIZE)

    def nearest_road_point(self, x, y):
        """Return the closest valid road point to (x, y) for error recovery.

        Args:
            x: Possibly invalid x coordinate.
            y: Possibly invalid y coordinate.

        Returns:
            A (x, y) tuple lying on a street inside the map.
        """
        x = min(max(int(x), 0), MAP_SIZE)
        y = min(max(int(y), 0), MAP_SIZE)
        if self.is_on_road(x, y):
            return (x, y)
        return (self._nearest_multiple(x), y)

    def spawn_point(self, rider_id, occupied):
        """Choose a deterministic starting road point for a new rider.

        Riders start in the middle of a street segment (a road point that is
        not a restaurant/customer location), avoiding occupied points.

        Args:
            rider_id: Identifier of the rider being spawned.
            occupied: Collection of (x, y) points already taken by riders.

        Returns:
            An (x, y) road point that is not occupied when possible.
        """
        candidates = self.spawn_candidates
        count = len(candidates)
        start = (rider_id * 7) % count
        for i in range(count):
            point = candidates[(start + i) % count]
            if point not in occupied:
                return point
        return candidates[start]

    def plan(self, start, goal):
        """Compute a street-constrained route from ``start`` to ``goal``.

        Args:
            start: (x, y) current position of the rider; must be on a road.
            goal: (x, y) target intersection.

        Returns:
            List of unit-step (x, y) points from start (exclusive) to goal
            (inclusive). Empty list when already at the goal.

        Raises:
            ValueError: If start is not on a road, goal is not an
                intersection, or no route exists.
        """
        sx, sy = start
        gx, gy = goal
        if not self.is_on_road(sx, sy):
            raise ValueError(f"start {start} is not on a road")
        if not self.is_intersection(gx, gy):
            raise ValueError(f"goal {goal} is not an intersection")
        if (sx, sy) == (gx, gy):
            return []
        # Special case: target directly above/below or on the same street.
        if sx == gx or sy == gy:
            return _line((sx, sy), (gx, gy))

        best = None
        for exit_point in self._exit_points((sx, sy)):
            prefix = _line((sx, sy), exit_point) if exit_point != (sx, sy) else []
            nodes = self._bfs(exit_point, (gx, gy))
            if nodes is None:
                continue
            route = prefix + self._expand(nodes)
            if best is None or len(route) < len(best):
                best = route
        if best is None:
            raise ValueError(f"no route from {start} to {goal}")
        return best

    def plan_multi(self, start, stops):
        """Plan a continuous route visiting several stops in order.

        Args:
            start: (x, y) starting position.
            stops: Ordered list of (x, y) intersections to visit.

        Returns:
            Concatenated list of unit-step points for the whole trip.
        """
        route = []
        current = start
        for stop in stops:
            route.extend(self.plan(current, stop))
            current = stop
        return route

    def _exit_points(self, start):
        """Return intersections from which a route can begin for ``start``."""
        x, y = start
        if self.is_intersection(x, y):
            return [start]
        if x % CELL_SIZE == 0:
            lo = (y // CELL_SIZE) * CELL_SIZE
            candidates = [(x, lo), (x, lo + CELL_SIZE)]
        else:
            lo = (x // CELL_SIZE) * CELL_SIZE
            candidates = [(lo, y), (lo + CELL_SIZE, y)]
        return [p for p in candidates if self.in_bounds(*p)]

    def _bfs(self, src, dst):
        """Breadth-first search over intersections from src to dst."""
        if src == dst:
            return [src]
        parent = {src: None}
        queue = deque([src])
        while queue:
            current = queue.popleft()
            if current == dst:
                break
            for nb in self._neighbors[current]:
                if nb not in parent:
                    parent[nb] = current
                    queue.append(nb)
        if dst not in parent:
            return None
        path = []
        node = dst
        while node is not None:
            path.append(node)
            node = parent[node]
        path.reverse()
        return path

    @staticmethod
    def _expand(nodes):
        """Expand a list of intersections into unit-step points (excluding the first)."""
        points = []
        for a, b in zip(nodes, nodes[1:]):
            points.extend(_line(a, b))
        return points
