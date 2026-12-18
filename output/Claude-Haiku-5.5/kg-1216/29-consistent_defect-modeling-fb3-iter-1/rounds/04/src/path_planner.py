"""Grid-based path planning for riders.

Riders always travel along streets. The planner prefers straight movement
and right-angle turns. When a rider is on a vertical street (x is a multiple
of 100) it moves vertically first; otherwise it moves horizontally first.
Because all locations lie on streets, this keeps every position on a street.
"""

from config import DEFAULT_CONFIG

CELL_SIZE = DEFAULT_CONFIG["cell_size"]


class Route:
    """An ordered list of corner waypoints forming a connected path.

    Attributes:
        waypoints: List of (x, y) corner points.
        current_index: Index of the waypoint currently being approached.
    """

    def __init__(self, waypoints=None):
        """Create a route.

        Args:
            waypoints: Optional iterable of (x, y) points.
        """
        self.waypoints = [tuple(p) for p in (waypoints or [])]
        self.current_index = 0

    def segments(self):
        """Return consecutive (start, end) pairs of the route."""
        return list(zip(self.waypoints, self.waypoints[1:]))

    def length(self):
        """Return the total Manhattan length of the route in units."""
        return sum(PathPlanner.manhattan(a, b) for a, b in self.segments())

    def current_waypoint(self):
        """Return the waypoint at ``current_index`` or None."""
        if 0 <= self.current_index < len(self.waypoints):
            return self.waypoints[self.current_index]
        return None

    def advance(self):
        """Move to the next waypoint and return it (or None at the end)."""
        self.current_index += 1
        return self.current_waypoint()


class PathPlanner:
    """Computes street-following routes and per-tick rider movement.

    Attributes:
        grid_size: Number of cells per map side (8).
    """

    def __init__(self, grid_size=DEFAULT_CONFIG["grid_cells"]):
        """Create a path planner.

        Args:
            grid_size: Number of cells per side of the map.
        """
        self.grid_size = grid_size

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def is_directly_aligned(pos, target):
        """Return True if ``pos`` is directly above, below, left or right of
        ``target`` (special case handled by straight-line movement)."""
        return pos != target and (pos[0] == target[0] or pos[1] == target[1])

    @staticmethod
    def corner_between(start, target):
        """Return the corner points of a street-following path.

        Args:
            start: (x, y) start point, located on a street.
            target: (x, y) destination point.

        Returns:
            list[tuple[int, int]]: Points including start and target.
        """
        sx, sy = start
        tx, ty = target
        if start == target:
            return [start]
        if sx == tx or sy == ty:
            return [start, target]
        if sx % CELL_SIZE == 0:
            return [start, (sx, ty), target]
        return [start, (tx, sy), target]

    def plan_route(self, points):
        """Build a connected route through a sequence of points.

        Args:
            points: Ordered list of (x, y) points, e.g. rider position,
                restaurant, customer. Multi-destination path optimisation is
                achieved by travelling the points in the given order.

        Returns:
            Route: The connected route of corner waypoints.
        """
        waypoints = []
        for a, b in zip(points, points[1:]):
            for point in self.corner_between(tuple(a), tuple(b)):
                if not waypoints or waypoints[-1] != point:
                    waypoints.append(point)
        if len(points) == 1:
            waypoints = [tuple(points[0])]
        return Route(waypoints)

    @staticmethod
    def next_position(start, target, speed):
        """Advance a rider up to ``speed`` units toward ``target``.

        Movement follows streets: vertical first on a vertical street, and
        horizontal first otherwise. A rider directly above/below/left/right of
        the target moves in a straight line. Leftover movement after a corner
        is applied on the second axis within the same tick.

        Args:
            start: Current (x, y) position.
            target: Destination (x, y) position.
            speed: Maximum distance in units for this tick.

        Returns:
            tuple[int, int]: New (x, y) position.
        """
        x, y = start
        tx, ty = target
        remaining = int(speed)
        while remaining > 0 and (x, y) != (tx, ty):
            if x == tx:
                axis = "y"
            elif y == ty:
                axis = "x"
            elif x % CELL_SIZE == 0:
                axis = "y"
            else:
                axis = "x"
            if axis == "x":
                delta = tx - x
                step = min(abs(delta), remaining)
                x += step if delta > 0 else -step
            else:
                delta = ty - y
                step = min(abs(delta), remaining)
                y += step if delta > 0 else -step
            remaining -= step
        return x, y
