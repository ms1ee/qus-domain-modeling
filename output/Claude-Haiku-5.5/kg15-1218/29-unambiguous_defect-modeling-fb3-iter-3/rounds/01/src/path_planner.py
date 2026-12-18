"""Grid-based path planning for riders.

Riders move only along streets. A route between two street points is
composed of axis-aligned segments and at most one right-angle turn. The
planner prefers the corner that keeps the rider on the street it is already
travelling on, and handles degenerate cases where the rider is already on the
same horizontal or vertical line as the target.
"""

from grid_map import CELL_SIZE, GridMap, is_road, manhattan


class PathPlanner:
    """Computes street-following routes on the grid map."""

    def __init__(self, grid_map=None):
        """Create a planner bound to a grid map.

        Args:
            grid_map: Optional ``GridMap``; a default map is created if None.
        """
        self.grid_map = grid_map if grid_map is not None else GridMap()

    def plan(self, start, target):
        """Plan a route from ``start`` to ``target``.

        The returned list excludes the start point and ends with the target.
        Consecutive points always share an x or y coordinate.

        Args:
            start: Tuple ``(x, y)`` of a point on a road.
            target: Tuple ``(x, y)`` of a point on a road.

        Returns:
            List of waypoint tuples (empty if already at the target).

        Raises:
            ValueError: If the start or target is not on a road.
        """
        sx, sy = start
        tx, ty = target
        if not is_road(sx, sy) or not is_road(tx, ty):
            raise ValueError(
                f"Route endpoints must lie on roads: {start} -> {target}")
        if (sx, sy) == (tx, ty):
            return []
        # Same horizontal or vertical line: a straight move along the street.
        if sx == tx or sy == ty:
            return [(tx, ty)]
        # Keep travelling along the street the rider is already on.
        if sy % CELL_SIZE == 0:
            corner = (tx, sy)
        else:
            corner = (sx, ty)
        return [corner, (tx, ty)]

    def plan_route(self, start, stops):
        """Plan one continuous route through several destinations in order.

        Args:
            start: Tuple ``(x, y)`` starting point.
            stops: Ordered list of destination tuples.

        Returns:
            Concatenated list of waypoints across all stops.
        """
        waypoints = []
        current = start
        for stop in stops:
            waypoints.extend(self.plan(current, stop))
            current = stop
        return waypoints

    @staticmethod
    def path_length(start, path):
        """Return the total travelled length of a waypoint list.

        Args:
            start: Tuple ``(x, y)`` starting point.
            path: Waypoint list as returned by ``plan``.

        Returns:
            Sum of Manhattan lengths of consecutive segments.
        """
        total = 0
        current = start
        for point in path:
            total += manhattan(current, point)
            current = point
        return total
