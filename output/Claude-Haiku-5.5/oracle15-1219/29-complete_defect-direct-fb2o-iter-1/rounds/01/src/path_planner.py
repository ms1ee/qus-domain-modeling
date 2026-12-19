"""Grid-based path planning for the 800x800 map (8x8 cells of 100x100).

Streets lie on grid lines (coordinates that are multiples of 100). Routes
are built from axis-aligned segments only, and the planner prefers corner
choices whose segments run along streets. A target that lies directly above
or below (or left/right of) the start is reached by a single straight leg,
which is the "special case" handled by the rider.
"""

GRID_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = GRID_SIZE // CELL_SIZE  # 8


class PathPlanner:
    """Stateless helper that produces waypoint routes on the street grid."""

    @staticmethod
    def is_street_coord(value):
        """Return True if the coordinate lies on a street (grid line).

        Args:
            value: A single x or y coordinate.
        """
        return value % CELL_SIZE == 0

    @staticmethod
    def is_aligned(start, goal):
        """Return True if start and goal share an x or y coordinate.

        This is the special case where the target is directly above,
        below, left or right of the current position.
        """
        return start[0] == goal[0] or start[1] == goal[1]

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def plan(start, goal):
        """Compute waypoints from ``start`` to ``goal``.

        The start point itself is not included. The last waypoint is always
        ``goal`` (unless start equals goal, in which case the list is empty).
        Every consecutive pair of points is axis-aligned.

        Args:
            start: (x, y) current position.
            goal: (x, y) destination.

        Returns:
            list[tuple[int, int]] of waypoints.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        if PathPlanner.is_aligned(start, goal):
            return [goal]

        # Two possible single-corner routes.
        h_corner = (goal[0], start[1])  # horizontal first, then vertical
        v_corner = (start[0], goal[1])  # vertical first, then horizontal

        # Score how many segments run along a street line.
        h_score = int(PathPlanner.is_street_coord(start[1])) + int(
            PathPlanner.is_street_coord(goal[0])
        )
        v_score = int(PathPlanner.is_street_coord(start[0])) + int(
            PathPlanner.is_street_coord(goal[1])
        )
        corner = v_corner if v_score > h_score else h_corner
        return [corner, goal]

    @staticmethod
    def route(start, stops):
        """Build the full point sequence visiting ``stops`` in order.

        Args:
            start: (x, y) starting position.
            stops: iterable of (x, y) destinations.

        Returns:
            list of points beginning with ``start``.
        """
        points = [(int(start[0]), int(start[1]))]
        current = points[0]
        for stop in stops:
            for waypoint in PathPlanner.plan(current, stop):
                points.append(waypoint)
            current = (int(stop[0]), int(stop[1]))
        return points

    @staticmethod
    def route_length(points):
        """Return the total Manhattan length of a point sequence."""
        total = 0
        for a, b in zip(points, points[1:]):
            total += PathPlanner.manhattan(a, b)
        return total
