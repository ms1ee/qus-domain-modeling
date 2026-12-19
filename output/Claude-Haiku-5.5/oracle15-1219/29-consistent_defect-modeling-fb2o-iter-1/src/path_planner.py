"""Grid-based path planning for riders.

Streets are the grid lines where ``x % 100 == 0`` or ``y % 100 == 0``.
Riders always travel along streets, using straight segments and right-angle
turns only. A rider that starts off the street grid first moves horizontally
onto the nearest street to its left (grid-line x = floor(x / 100) * 100).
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
        x, y = point[0], point[1]
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def build_path(self, start: Sequence[int], goal: Sequence[int]) -> List[Point]:
        """Build a street-following path from ``start`` to ``goal``.

        The returned list contains the waypoints after ``start`` and ends with
        ``goal``. An empty list means the start already equals the goal.

        Special cases:
            * Off-street start: a short horizontal move onto the nearest
              street to the left comes first.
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
        c = self.cell_size
        sx, sy = int(start[0]), int(start[1])
        gx, gy = int(goal[0]), int(goal[1])
        if (sx, sy) == (gx, gy):
            return []

        path: List[Point] = []
        if not self.is_on_street((sx, sy)):
            snapped_x = (sx // c) * c
            path.append((snapped_x, sy))
            sx = snapped_x
            if (sx, sy) == (gx, gy):
                return path

        if sx == gx or sy == gy:
            path.append((gx, gy))
            return path

        if sx % c == 0:
            corner = (sx, gy)
        else:
            corner = (gx, sy)
        path.extend([corner, (gx, gy)])
        return path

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
        current = (int(start[0]), int(start[1]))
        for stop in stops:
            route.extend(self.build_path(current, stop))
            current = (int(stop[0]), int(stop[1]))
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
        x, y = int(pos[0]), int(pos[1])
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
        current = (int(start[0]), int(start[1]))
        for point in path:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = (point[0], point[1])
        return total
