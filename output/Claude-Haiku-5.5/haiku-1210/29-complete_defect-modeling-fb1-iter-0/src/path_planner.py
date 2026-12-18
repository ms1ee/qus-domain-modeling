"""Grid-based path planning for the 8x8 street grid.

The map is 800x800 units divided into 8x8 cells of 100x100 units. Streets
are the grid lines where x or y is a multiple of CELL_SIZE. Routes are
returned as lists of waypoints; every leg between two consecutive waypoints
is axis-aligned (horizontal or vertical).
"""

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = 8


def manhattan(a, b):
    """Return the Manhattan distance between two (x, y) points.

    Args:
        a: First point as a sequence ``(x, y)``.
        b: Second point as a sequence ``(x, y)``.

    Returns:
        The integer distance ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def grid_cell(x, y):
    """Return the ``(column, row)`` grid cell that contains point ``(x, y)``.

    Args:
        x: X coordinate (0-800).
        y: Y coordinate (0-800).

    Returns:
        Tuple ``(col, row)`` with values in the range 0-7.
    """
    col = min(max(int(x) // CELL_SIZE, 0), GRID_DIMENSION - 1)
    row = min(max(int(y) // CELL_SIZE, 0), GRID_DIMENSION - 1)
    return col, row


def route_length(start, waypoints):
    """Return the total travel distance along a list of waypoints.

    Args:
        start: Starting point ``(x, y)``.
        waypoints: Ordered list of points ``(x, y)`` to visit.

    Returns:
        Sum of Manhattan distances between consecutive points.
    """
    total = 0
    current = tuple(start)
    for point in waypoints:
        total += manhattan(current, point)
        current = tuple(point)
    return total


class PathPlanner:
    """Plans right-angle routes that prefer movement along streets.

    The planner never produces diagonal legs. When a rider and its target
    are not aligned, two L-shaped candidates exist. The candidate whose legs
    lie on street lines is preferred. Riders that share a row or column with
    the target travel in a straight line (the "directly above or below"
    special case).

    The planner is stateless with respect to other riders, so it cannot
    create mutual waiting cycles. This keeps the simulation free of
    deadlocks.
    """

    def __init__(self, street_grid_enabled=True):
        """Create a planner.

        Args:
            street_grid_enabled: When True, prefer routes along streets.
                When False, always use the horizontal-first corner.
        """
        self.street_grid_enabled = bool(street_grid_enabled)

    @staticmethod
    def is_street_segment(p, q):
        """Return True if the axis-aligned segment ``p -> q`` lies on a street.

        Args:
            p: Start point ``(x, y)``.
            q: End point ``(x, y)``.

        Returns:
            True when the segment is horizontal on a street row or vertical
            on a street column.
        """
        if p[1] == q[1]:
            return p[1] % CELL_SIZE == 0
        if p[0] == q[0]:
            return p[0] % CELL_SIZE == 0
        return False

    def _street_score(self, start, corner, goal):
        """Return how many legs of the L-shaped route lie on streets."""
        return (int(self.is_street_segment(start, corner))
                + int(self.is_street_segment(corner, goal)))

    def plan(self, start, goal):
        """Plan a route from ``start`` to ``goal``.

        Args:
            start: Current position ``(x, y)``.
            goal: Target position ``(x, y)``.

        Returns:
            List of waypoints ending at ``goal``. An empty list is returned
            when ``start`` already equals ``goal``.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        # Special case: directly above/below or in the same row.
        if start[0] == goal[0] or start[1] == goal[1]:
            return [goal]

        corner_horizontal = (goal[0], start[1])
        corner_vertical = (start[0], goal[1])
        corner = corner_horizontal
        if self.street_grid_enabled:
            score_h = self._street_score(start, corner_horizontal, goal)
            score_v = self._street_score(start, corner_vertical, goal)
            if score_v > score_h:
                corner = corner_vertical
        elif False:  # pragma: no cover - keeps the branch explicit
            corner = corner_vertical
        return [corner, goal]

    def plan_route(self, start, stops):
        """Plan a continuous route that visits several stops in order.

        This is used for multi-destination optimisation, for example rider
        position -> restaurant -> customer.

        Args:
            start: Starting position ``(x, y)``.
            stops: Ordered list of stop positions.

        Returns:
            Concatenated list of waypoints for all legs.
        """
        route = []
        current = (int(start[0]), int(start[1]))
        for stop in stops:
            leg = self.plan(current, stop)
            route.extend(leg)
            current = (int(stop[0]), int(stop[1]))
        return route
