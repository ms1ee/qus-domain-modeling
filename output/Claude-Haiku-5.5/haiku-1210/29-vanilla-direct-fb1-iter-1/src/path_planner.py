"""Grid-based path planning for riders.

The map is 800x800 units divided into 8x8 cells of 100x100 units. Streets lie
on grid lines (coordinates that are multiples of 100). Cell centres lie at
coordinates such as 50, 150, 250, ... Paths are composed of straight,
axis-aligned segments joined by right-angle turns.
"""

GRID_SIZE = 800
CELL_SIZE = 100


class PathPlanner:
    """Computes right-angle, street-preferring routes between two points."""

    @staticmethod
    def is_street_point(x, y):
        """Return True if the point lies on a street (a grid line).

        Args:
            x (int): X coordinate.
            y (int): Y coordinate.

        Returns:
            bool: True when x or y is aligned with a grid line.
        """
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def clamp(value):
        """Clamp a coordinate into the valid map range.

        Args:
            value (int | float): Coordinate value.

        Returns:
            int: Coordinate within 0..GRID_SIZE.
        """
        return max(0, min(GRID_SIZE, int(value)))

    @classmethod
    def plan(cls, start, goal):
        """Compute waypoints from ``start`` to ``goal``.

        The returned list excludes the start point and ends with the goal.
        When the two points share an x or y coordinate a straight segment is
        used. Otherwise a single right-angle corner is chosen; the corner that
        keeps more segments on streets is preferred, with horizontal-first as
        the tie-breaker. Every returned waypoint is axis-aligned with the
        previous point, so riders never cut across blocks diagonally.

        Args:
            start (tuple[int, int]): Starting coordinates.
            goal (tuple[int, int]): Destination coordinates.

        Returns:
            list[tuple[int, int]]: Ordered waypoints (may be empty).
        """
        sx, sy = cls.clamp(start[0]), cls.clamp(start[1])
        gx, gy = cls.clamp(goal[0]), cls.clamp(goal[1])
        if (sx, sy) == (gx, gy):
            return []
        if sx == gx or sy == gy:
            return [(gx, gy)]

        # Horizontal-first corner: segments along y=sy then x=gx.
        h_score = int(sy % CELL_SIZE == 0) + int(gx % CELL_SIZE == 0)
        # Vertical-first corner: segments along x=sx then y=gy.
        v_score = int(sx % CELL_SIZE == 0) + int(gy % CELL_SIZE == 0)
        if h_score >= v_score:
            corner = (gx, sy)
        else:
            corner = (sx, gy)
        return [corner, (gx, gy)]

    @staticmethod
    def route_length(points):
        """Return the total street distance along a polyline.

        Args:
            points (list[tuple[int, int]]): Consecutive points, starting point
                included as the first element.

        Returns:
            int: Sum of Manhattan distances between consecutive points.
        """
        total = 0
        for a, b in zip(points, points[1:]):
            total += abs(b[0] - a[0]) + abs(b[1] - a[1])
        return total
