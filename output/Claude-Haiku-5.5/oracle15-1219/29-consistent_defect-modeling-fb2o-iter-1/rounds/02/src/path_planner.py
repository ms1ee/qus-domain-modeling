"""Grid-based path planning for riders.

Streets are the grid lines where ``x % 100 == 0`` or ``y % 100 == 0``.
Riders always travel along streets, using straight segments and right-angle
turns only.
"""

from typing import List, Sequence, Tuple

Point = Tuple[int, int]


class PathPlanner:
    """Plans and advances rider movement along the street grid.

    Attributes:
        grid_size: Number of cells per axis (8).
        cell_size: Size of one cell in map units (100).
        map_size: Total map size in units (800).
    """

    def __init__(self, grid_size: int = 8, cell_size: int = 100) -> None:
        """Initialise the planner.

        Args:
            grid_size: Number of grid cells along one axis.
            cell_size: Edge length of one grid cell in map units.
        """
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.map_size = grid_size * cell_size

    def is_on_street(self, point: Sequence[int]) -> bool:
        """Return True if ``point`` lies on a street (grid line).

        Args:
            point: Coordinates ``(x, y)``.
        """
        x, y = point
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def build_path(self, start: Sequence[int], goal: Sequence[int]) -> List[Point]:
        """Build a street-following path from ``start`` to ``goal``.

        The returned list contains the waypoints after ``start`` and ends with
        ``goal``. An empty list means the start already equals the goal.

        Special cases:
            * Same column or row as the goal (rider directly above/below or
              beside the target): a straight single-segment path is used.
            * Otherwise a single right-angle turn is used. A rider on a
              vertical street turns onto the goal's row first; a rider on a
              horizontal street moves along it first.

        Args:
            start: Current position ``(x, y)``.
            goal: Target position ``(x, y)``.

        Returns:
            List of waypoints ``[(x, y), ...]``.
        """
        sx, sy = start[0], start[1]
        gx, gy = goal[0], goal[1]
        if (sx, sy) == (gx, gy):
            return []
        if sx == gx or sy == gy:
            return [(gx, gy)]
        if sx % self.cell_size == 0:
            corner = (sx, gy)
        else:
            corner = (gx, sy)
        return [corner, (gx, gy)]

    def build_route(self, start: Sequence[int], stops: Sequence[Sequence[int]]) -> List[Point]:
        """Build one continuous route through several destinations.

        Used for the multi-destination case (restaurant then customer): the
        route is the concatenation of the paths between consecutive stops.

        Args:
            start: Starting position ``(x, y)``.
            stops: Ordered destinations.

        Returns:
            Waypoints after ``start`` covering all stops in order.
        """
        route: List[Point] = []
        current = (start[0], start[1])
        for stop in stops:
            route.extend(self.build_path(current, stop))
            current = (stop[0], stop[1])
        return route

    def advance(self, pos: Sequence[int], path: Sequence[Point],
                speed: int) -> Tuple[Point, List[Point]]:
        """Move up to ``speed`` units along ``path`` without mutating inputs.

        Args:
            pos: Current position ``(x, y)``.
            path: Remaining waypoints.
            speed: Maximum distance to travel this tick.

        Returns:
            Tuple ``(new_position, remaining_waypoints)``.
        """
        x, y = pos[0], pos[1]
        remaining = list(path)
        budget = int(speed)
        while budget > 0 and remaining:
            tx, ty = remaining[0]
            dist = abs(tx - x) + abs(ty - y)
            if dist <= budget:
                x, y = tx, ty
                budget -= dist
                remaining.pop(0)
            else:
                if x != tx:
                    step = min(budget, abs(tx - x))
                    x += step if tx > x else -step
                else:
                    step = min(budget, abs(ty - y))
                    y += step if ty > y else -step
                budget = 0
        return (x, y), remaining

    def path_length(self, start: Sequence[int], path: Sequence[Point]) -> int:
        """Return the total Manhattan length of ``path`` starting at ``start``.

        Args:
            start: Starting position.
            path: Waypoints.
        """
        total = 0
        current = (start[0], start[1])
        for point in path:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = point
        return total
