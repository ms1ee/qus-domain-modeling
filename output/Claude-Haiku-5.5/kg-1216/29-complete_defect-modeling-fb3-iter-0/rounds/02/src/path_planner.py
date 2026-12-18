"""Grid-based path planning.

The 8x8 grid has 100x100 cells. Positions are cell centres. Streets are the
rows and columns of cell centres, so every movement step goes from one
cell to an adjacent cell along a street (horizontal or vertical).
"""

from typing import Iterable, List, Optional, Sequence, Set, Tuple

from config import get_config

Point = Tuple[int, int]


class PathPlanner:
    """Computes right-angle, street-following paths on the grid."""

    def __init__(self, grid_size: Optional[int] = None,
                 cell_size: Optional[int] = None) -> None:
        """Create a planner.

        Args:
            grid_size: Number of cells per row/column (defaults to config).
            cell_size: Size of one cell in units (defaults to config).
        """
        self.grid_size = int(grid_size if grid_size is not None
                             else get_config("grid_size"))
        self.cell_size = int(cell_size if cell_size is not None
                             else get_config("cell_size"))

    def _axis_steps(self, start: int, goal: int) -> List[int]:
        """Return the cell-centre coordinates from ``start`` (exclusive) to ``goal``."""
        if start == goal:
            return []
        step = self.cell_size if goal > start else -self.cell_size
        values = list(range(start + step, goal, step))
        values.append(goal)
        return values

    def x_first_path(self, start: Point, goal: Point) -> List[Point]:
        """Path that moves horizontally first, then vertically.

        Args:
            start: Starting point (excluded from the result).
            goal: Destination point (included in the result).

        Returns:
            Ordered list of waypoints.
        """
        sx, sy = start
        gx, gy = goal
        path = [(x, sy) for x in self._axis_steps(sx, gx)]
        path += [(gx, y) for y in self._axis_steps(sy, gy)]
        return path

    def y_first_path(self, start: Point, goal: Point) -> List[Point]:
        """Path that moves vertically first, then horizontally.

        Args:
            start: Starting point (excluded from the result).
            goal: Destination point (included in the result).

        Returns:
            Ordered list of waypoints.
        """
        sx, sy = start
        gx, gy = goal
        path = [(sx, y) for y in self._axis_steps(sy, gy)]
        path += [(x, gy) for x in self._axis_steps(sx, gx)]
        return path

    def plan(self, start: Sequence[int], goal: Sequence[int],
             blocked: Optional[Iterable[Point]] = None) -> List[Point]:
        """Plan a street-following path from ``start`` to ``goal``.

        The planner prefers the horizontal-first route. If an intermediate
        cell is occupied by another rider (``blocked``), the vertical-first
        route is used instead. Because riders never wait for each other,
        no circular wait (deadlock) can form.

        Args:
            start: Current position ``(x, y)``.
            goal: Destination position ``(x, y)``.
            blocked: Points occupied by other riders.

        Returns:
            Waypoints from the start (excluded) to the goal (included).
        """
        start_pt = (int(start[0]), int(start[1]))
        goal_pt = (int(goal[0]), int(goal[1]))
        if start_pt == goal_pt:
            return []
        blocked_set: Set[Point] = set(blocked or ())
        primary = self.x_first_path(start_pt, goal_pt)
        if not any(p in blocked_set for p in primary[:-1]):
            return primary
        alternative = self.y_first_path(start_pt, goal_pt)
        if not any(p in blocked_set for p in alternative[:-1]):
            return alternative
        return primary

    def plan_route(self, start: Sequence[int], restaurant: Sequence[int],
                   customer: Sequence[int],
                   blocked: Optional[Iterable[Point]] = None) -> List[Point]:
        """Plan the continuous route start -> restaurant -> customer.

        Args:
            start: Rider's current position.
            restaurant: Pickup point.
            customer: Delivery point.
            blocked: Points occupied by other riders.

        Returns:
            Concatenated waypoints (start excluded).
        """
        blocked_list = list(blocked or ())
        first = self.plan(start, restaurant, blocked_list)
        second = self.plan(restaurant, customer, blocked_list)
        return first + second

    @staticmethod
    def is_aligned(start: Sequence[int], goal: Sequence[int]) -> bool:
        """Return True when start and goal share a column or row.

        This is the special case of a target directly above/below (or
        beside) the rider, which is handled by a straight-line movement.
        """
        same_column = start[0] == goal[0] and start[1] != goal[1]
        same_row = start[1] == goal[1] and start[0] != goal[0]
        return same_column or same_row

    @staticmethod
    def route_length(start: Sequence[int], points: Iterable[Point]) -> int:
        """Return the total Manhattan length of a waypoint sequence."""
        total = 0
        cur = (int(start[0]), int(start[1]))
        for point in points:
            total += abs(point[0] - cur[0]) + abs(point[1] - cur[1])
            cur = point
        return total

    def in_bounds(self, point: Sequence[int]) -> bool:
        """Return True if ``point`` lies inside the map."""
        limit = self.grid_size * self.cell_size
        return 0 <= point[0] <= limit and 0 <= point[1] <= limit
