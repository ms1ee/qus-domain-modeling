"""Grid-based route planning with a preference for streets.

Routes are sequences of axis-aligned waypoints.  Every leg is a straight
horizontal or vertical move, so a rider always travels along a road whenever
the start point lies on one.  Riders do not block each other, so a deadlock
cannot occur; conflicts are avoided by letting riders share street segments.
"""

from grid_map import GridMap


class PathPlanner:
    """Computes right-angle routes on the street grid.

    Attributes:
        grid_map (GridMap): Map description used for street checks.
        grid_dimensions (int): Number of cells per row/column.
    """

    def __init__(self, grid_map=None):
        """Create a planner.

        Args:
            grid_map: Optional GridMap; a default 8x8 map is created otherwise.
        """
        self.grid_map = grid_map if grid_map is not None else GridMap()
        self.grid_dimensions = self.grid_map.grid_dimensions

    def is_special_case(self, start, goal):
        """Return True when the rider is directly above/below or beside the target.

        In these cases the route is a single straight segment.

        Args:
            start: (x, y) current position.
            goal: (x, y) target position.

        Returns:
            bool: Whether the straight-line special case applies.
        """
        if start == goal:
            return False
        return start[0] == goal[0] or start[1] == goal[1]

    def plan_route(self, start, goal):
        """Plan a street-following route from ``start`` to ``goal``.

        Args:
            start: (x, y) starting point.
            goal: (x, y) destination.

        Returns:
            list[tuple[int, int]]: Waypoints ending with ``goal``; empty when
            the rider is already at the goal.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        if start[0] == goal[0] or start[1] == goal[1]:
            # Directly above/below or beside the target: straight line.
            return [goal]
        cell = self.grid_map.cell_size
        horizontal_first_ok = start[1] % cell == 0
        vertical_first_ok = start[0] % cell == 0
        if horizontal_first_ok or not vertical_first_ok:
            corner = (goal[0], start[1])
        else:
            corner = (start[0], goal[1])
        return [corner, goal]

    @staticmethod
    def route_length(points, start):
        """Return the total Manhattan length of a polyline.

        Args:
            points: Waypoints in order.
            start: Starting (x, y) point.

        Returns:
            int: Sum of axis-aligned segment lengths.
        """
        total = 0
        prev = start
        for point in points:
            total += abs(point[0] - prev[0]) + abs(point[1] - prev[1])
            prev = point
        return total
