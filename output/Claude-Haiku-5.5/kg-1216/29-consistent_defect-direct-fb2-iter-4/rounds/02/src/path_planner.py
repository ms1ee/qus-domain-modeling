"""Grid-based path planning for riders on the 8x8 street network.

The map is 800x800 units, divided into 100x100 cells.  Streets lie on grid
lines (x or y is a multiple of 100).  Restaurant and customer locations are
intersections, so every planned route is an axis-aligned, street-following
path with at most one right-angle turn per leg.

Deadlock avoidance: riders never block one another (they may share streets
freely) and the planner is stateless and deterministic, so no waiting cycles
between riders can form.
"""

from typing import List, Sequence, Tuple

Point = Tuple[int, int]


class PathPlanner:
    """Plans street-following routes between grid points.

    Attributes:
        cell_size: Size of one grid cell in units (100).
        map_size: Maximum coordinate value (800).
    """

    def __init__(self, cell_size: int = 100, map_size: int = 800) -> None:
        """Create a planner for a square map.

        Args:
            cell_size: Grid cell size in units.
            map_size: Map width/height in units.
        """
        self.cell_size = cell_size
        self.map_size = map_size

    def is_in_bounds(self, point: Point) -> bool:
        """Return True if ``point`` lies inside the map (inclusive)."""
        x, y = point
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_on_road(self, point: Point) -> bool:
        """Return True if ``point`` lies on a street (a grid line)."""
        x, y = point
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def plan(self, start: Point, goal: Point) -> Tuple[List[Point], bool]:
        """Plan a street-following route from ``start`` to ``goal``.

        Movement prefers the street the rider is currently on: if the rider is
        on a horizontal street it first moves horizontally, otherwise it first
        moves vertically.  Directly above/below (or left/right of) the target
        is handled as a straight special case.

        Args:
            start: Current rider position (must lie on a street).
            goal: Destination (must lie on a street, normally an intersection).

        Returns:
            A tuple ``(waypoints, special_case)``.  ``waypoints`` excludes the
            start point and ends with ``goal``; it is empty if the rider is
            already there.  ``special_case`` is True when the route is a
            straight line (rider directly above/below or beside the target).

        Raises:
            ValueError: If a point is out of bounds or not on a street.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if not (self.is_in_bounds(start) and self.is_in_bounds(goal)):
            raise ValueError(f"Points {start} -> {goal} are outside the map.")
        if not self.is_on_road(start):
            raise ValueError(f"Start point {start} is not on a street.")
        if not self.is_on_road(goal):
            raise ValueError(f"Goal point {goal} is not on a street.")
        if start == goal:
            return [], False

        sx, sy = start
        gx, gy = goal
        # Special case: directly above/below or beside the target -> straight line.
        if sx == gx or sy == gy:
            return [goal], True

        if sy % self.cell_size == 0:
            # On a horizontal street: go along it, then turn onto the target's street.
            corner = (gx, sy)
        else:
            # On a vertical street: go along it, then turn onto the target's street.
            corner = (sx, gy)
        return [corner, goal], False

    def plan_multi(self, start: Point, stops: Sequence[Point]) -> List[Point]:
        """Plan a continuous route visiting ``stops`` in the given order.

        Used for the restaurant -> customer path of an order (multi-destination
        path optimisation: each leg is planned from the previous stop, so the
        route is continuous).

        Args:
            start: Initial position.
            stops: Ordered destinations.

        Returns:
            Concatenated waypoints (excluding ``start``).
        """
        waypoints: List[Point] = []
        current = (int(start[0]), int(start[1]))
        for stop in stops:
            legs, _ = self.plan(current, stop)
            waypoints.extend(legs)
            current = (int(stop[0]), int(stop[1]))
        return waypoints

    @staticmethod
    def path_length(start: Point, waypoints: Sequence[Point]) -> int:
        """Return the total Manhattan length of a polyline.

        Args:
            start: First point of the polyline.
            waypoints: Subsequent points.

        Returns:
            Sum of Manhattan distances between consecutive points.
        """
        total = 0
        current = start
        for point in waypoints:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = point
        return total
