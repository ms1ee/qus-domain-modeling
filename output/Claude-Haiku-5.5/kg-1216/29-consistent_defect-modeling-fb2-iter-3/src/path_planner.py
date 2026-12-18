"""Grid-based path planning for riders.

Riders travel along streets (grid lines). Movement uses right-angle
turns only. When a rider is on a horizontal street it moves horizontally
first; otherwise it moves vertically first. Occupied positions of other
riders are avoided when an alternative axis is available, and when no
alternative exists the rider proceeds anyway so that no rider is ever
permanently blocked (deadlock avoidance).
"""

from grid_map import GridMap, CELL_SIZE


class Route:
    """A planned route described by its corner waypoints.

    Attributes:
        waypoints: list of (x, y) tuples, starting at the origin point.
        total_distance: Sum of Manhattan lengths of all route segments.
    """

    def __init__(self, waypoints, total_distance):
        """Create a route.

        Args:
            waypoints: Ordered list of (x, y) tuples.
            total_distance: Total travelled length in units.
        """
        self.waypoints = list(waypoints)
        self.total_distance = int(total_distance)

    def __repr__(self):
        return f"Route(waypoints={self.waypoints}, total_distance={self.total_distance})"


class PathPlanner:
    """Computes street-following routes and single movement steps."""

    def __init__(self, grid_size=8):
        """Create a planner.

        Args:
            grid_size: Number of cells per side of the map (8 by default).
        """
        self.grid_size = grid_size
        self.grid = GridMap()

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two points.

        Args:
            a: (x, y) tuple.
            b: (x, y) tuple.

        Returns:
            Integer Manhattan distance.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def prefer_horizontal(x, y):
        """Decide the preferred movement axis from the current position.

        A point on a horizontal street (y aligned to the grid) moves
        horizontally first. A point only on a vertical street moves
        vertically first. Otherwise horizontal is used.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.

        Returns:
            True if horizontal movement should be attempted first.
        """
        on_horizontal_street = y % CELL_SIZE == 0
        on_vertical_street = x % CELL_SIZE == 0
        return on_horizontal_street or not on_vertical_street

    @classmethod
    def corner_between(cls, a, b):
        """Return the single corner point used for a right-angle route a -> b.

        Args:
            a: Start (x, y).
            b: End (x, y).

        Returns:
            (x, y) corner point.
        """
        if cls.prefer_horizontal(a[0], a[1]):
            return (b[0], a[1])
        return (a[0], b[1])

    def plan_route(self, start, stops):
        """Plan a continuous route from ``start`` through every stop in order.

        Redundant waypoints (corners that coincide with an endpoint) are
        removed so the route is a compact sequence of line segments.

        Args:
            start: Starting (x, y) point.
            stops: Ordered iterable of (x, y) destinations, e.g. restaurant
                then customer.

        Returns:
            A Route instance.
        """
        current = (int(start[0]), int(start[1]))
        waypoints = [current]
        total = 0
        for stop in stops:
            stop = (int(stop[0]), int(stop[1]))
            if stop == current:
                continue
            corner = self.corner_between(current, stop)
            if corner != current and corner != stop:
                waypoints.append(corner)
            waypoints.append(stop)
            current = stop
        for a, b in zip(waypoints, waypoints[1:]):
            total += self.manhattan(a, b)
        return Route(waypoints, total)

    @classmethod
    def step(cls, x, y, tx, ty, budget, occupied=frozenset()):
        """Compute one movement step toward a target along streets.

        The step moves at most ``budget`` units along one axis. The
        preferred axis is tried first. If the resulting point is occupied
        by another rider, the other axis is tried. If every option is
        occupied, the preferred option is used so the rider never stalls.

        Args:
            x: Current x.
            y: Current y.
            tx: Target x.
            ty: Target y.
            budget: Maximum units that may be moved this call.
            occupied: Set of (x, y) positions held by other riders.

        Returns:
            Tuple ``(new_x, new_y, used)`` where ``used`` is the distance moved.
        """
        if (x, y) == (tx, ty) or budget <= 0:
            return x, y, 0

        axes = ("x", "y") if cls.prefer_horizontal(x, y) else ("y", "x")
        candidates = []
        for axis in axes:
            if axis == "x" and x != tx:
                dist = min(budget, abs(tx - x))
                sign = 1 if tx > x else -1
                candidates.append((x + sign * dist, y, dist))
            elif axis == "y" and y != ty:
                dist = min(budget, abs(ty - y))
                sign = 1 if ty > y else -1
                candidates.append((x, y + sign * dist, dist))

        if not candidates:
            return x, y, 0

        for nx, ny, dist in candidates:
            if (nx, ny) not in occupied:
                return nx, ny, dist
        nx, ny, dist = candidates[0]
        return nx, ny, dist
