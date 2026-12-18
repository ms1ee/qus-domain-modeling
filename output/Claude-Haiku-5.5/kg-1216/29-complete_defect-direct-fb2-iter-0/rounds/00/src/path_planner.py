"""Grid-based path planning for the food delivery dispatch simulator.

The map is 800x800 units divided into an 8x8 grid of 100x100 cells. Streets
are the grid lines (coordinates that are multiples of 100). Cell centers lie
at coordinates 50, 150, ..., 750. Routes are sequences of axis-aligned
legs, preferring legs that travel along streets.
"""

GRID_CELL = 100
MAP_SIZE = 800


def manhattan(a, b):
    """Return the Manhattan distance between two points.

    Args:
        a: Tuple (x, y).
        b: Tuple (x, y).

    Returns:
        Integer distance |ax-bx| + |ay-by|.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def path_length(start, points):
    """Return the total Manhattan length of a route.

    Args:
        start: Starting point (x, y).
        points: Ordered list of waypoints (x, y).

    Returns:
        Total length in units.
    """
    total = 0
    current = start
    for point in points:
        total += manhattan(current, point)
        current = point
    return total


class PathPlanner:
    """Pathfinding logic for riders on the street grid.

    Provides:
        * straight-line plans when the target is directly above/below or
          beside the start (special case),
        * L-shaped plans that choose the corner producing the most
          street-aligned travel,
        * multi-destination plans for continuous routes (e.g. restaurant
          followed by customer).
    """

    @staticmethod
    def is_street_line(coord):
        """Return True if a coordinate lies on a street grid line.

        Args:
            coord: Integer coordinate value.

        Returns:
            True when the coordinate is a multiple of the grid cell size.
        """
        return coord % GRID_CELL == 0

    @classmethod
    def _segment_street_length(cls, a, b):
        """Return the length of segment a-b that runs along a street.

        Args:
            a: Segment start (x, y).
            b: Segment end (x, y).

        Returns:
            Length of the segment if it lies on a street, otherwise 0.
        """
        if a == b:
            return 0
        if a[1] == b[1]:
            return manhattan(a, b) if cls.is_street_line(a[1]) else 0
        if a[0] == b[0]:
            return manhattan(a, b) if cls.is_street_line(a[0]) else 0
        return 0

    @classmethod
    def plan(cls, start, goal):
        """Plan a route from ``start`` to ``goal``.

        The start point itself is not included in the result.

        Args:
            start: Current position (x, y).
            goal: Destination (x, y).

        Returns:
            List of waypoints ending at ``goal``. Empty if already there.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        # Special case: directly above/below or beside the target.
        if start[0] == goal[0] or start[1] == goal[1]:
            return [goal]
        corner_h = (goal[0], start[1])  # horizontal first, then vertical
        corner_v = (start[0], goal[1])  # vertical first, then horizontal
        score_h = (cls._segment_street_length(start, corner_h)
                   + cls._segment_street_length(corner_h, goal))
        score_v = (cls._segment_street_length(start, corner_v)
                   + cls._segment_street_length(corner_v, goal))
        corner = corner_h if score_h >= score_v else corner_v
        return [corner, goal]

    @classmethod
    def plan_multi(cls, start, stops):
        """Plan a continuous route through several destinations in order.

        Args:
            start: Starting position (x, y).
            stops: Ordered list of destinations (x, y).

        Returns:
            Concatenated waypoint list covering every stop.
        """
        route = []
        current = start
        for stop in stops:
            route.extend(cls.plan(current, stop))
            current = stop
        return route
