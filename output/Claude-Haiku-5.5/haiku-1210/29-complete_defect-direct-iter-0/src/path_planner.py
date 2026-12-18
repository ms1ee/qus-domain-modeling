"""Grid-based path planning for the 8x8 delivery map.

The map is an 800x800 coordinate system divided into 100x100 cells. Streets
are the grid lines where ``x % 100 == 0`` or ``y % 100 == 0``. Riders move
only horizontally or vertically, and the planner prefers corner points that
keep the travelled segment on a street. Riders never block each other, so
independent movement cannot create a deadlock; path conflicts are avoided
because every rider recomputes its own route each time it changes goal.
"""

from typing import List, Sequence, Tuple

Point = Tuple[int, int]


def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point ``(x, y)``.
        b: Second point ``(x, y)``.

    Returns:
        ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class PathPlanner:
    """Plans axis-aligned routes on the street grid."""

    def __init__(self, map_size: int = 800, cell_size: int = 100) -> None:
        """Create a planner.

        Args:
            map_size: Side length of the square map in units.
            cell_size: Side length of one grid cell in units.

        Raises:
            ValueError: If the sizes are not positive or do not divide evenly.
        """
        if map_size <= 0 or cell_size <= 0 or map_size % cell_size != 0:
            raise ValueError("map_size must be a positive multiple of cell_size")
        self.map_size = map_size
        self.cell_size = cell_size
        self.cells_per_side = map_size // cell_size

    def cell_index(self, x: int, y: int) -> Tuple[int, int]:
        """Return the grid cell index ``(grid_x, grid_y)`` containing a point.

        Coordinates on the far edge (e.g. 800) are assigned to the last cell.
        """
        gx = min(max(int(x), 0) // self.cell_size, self.cells_per_side - 1)
        gy = min(max(int(y), 0) // self.cell_size, self.cells_per_side - 1)
        return gx, gy

    def cell_center(self, x: int, y: int) -> Point:
        """Convert a coordinate into the centre point of its grid cell.

        Implements ``center_x = (grid_x // 100) * 100 + 50``.
        """
        gx, gy = self.cell_index(x, y)
        half = self.cell_size // 2
        return gx * self.cell_size + half, gy * self.cell_size + half

    def is_on_street(self, x: int, y: int) -> bool:
        """Return True if the point lies on a street grid line."""
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_special_case(self, start: Point, goal: Point) -> bool:
        """Return True when the goal is directly above/below or beside.

        In this case the rider moves in a single straight line.
        """
        return start != goal and (start[0] == goal[0] or start[1] == goal[1])

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Plan a route from ``start`` to ``goal``.

        Special cases:
            * Same point: empty route.
            * Same column or row (target directly above/below or beside):
              a single straight segment.

        General case: two candidate right-angle routes are compared. The one
        whose segments lie along streets is preferred; ties go to
        horizontal-first movement.

        Args:
            start: Current position ``(x, y)``.
            goal: Destination ``(x, y)``.

        Returns:
            Waypoints after ``start`` ending with ``goal``.
        """
        sx, sy = int(start[0]), int(start[1])
        gx, gy = int(goal[0]), int(goal[1])
        if (sx, sy) == (gx, gy):
            return []
        if sx == gx or sy == gy:
            return [(gx, gy)]
        cs = self.cell_size
        score_h = int(sy % cs == 0) + int(gx % cs == 0)
        score_v = int(sx % cs == 0) + int(gy % cs == 0)
        corner = (gx, sy) if score_h >= score_v else (sx, gy)
        return [corner, (gx, gy)]

    def plan_route(self, start: Point, stops: Sequence[Point]) -> List[Point]:
        """Plan a continuous multi-destination route through ``stops`` in order.

        Args:
            start: Starting position.
            stops: Ordered destinations (e.g. restaurant then customer).

        Returns:
            Concatenated waypoints after ``start``.
        """
        route: List[Point] = []
        current = (int(start[0]), int(start[1]))
        for stop in stops:
            target = (int(stop[0]), int(stop[1]))
            route.extend(self.plan(current, target))
            current = target
        return route

    @staticmethod
    def route_length(start: Point, route: Sequence[Point]) -> int:
        """Return the total Manhattan length of a route starting at ``start``."""
        total = 0
        current = start
        for point in route:
            total += manhattan(current, point)
            current = point
        return total

    @staticmethod
    def advance(
        position: Point, path: Sequence[Point], speed: int
    ) -> Tuple[Point, List[Point], int]:
        """Move along a path by at most ``speed`` units.

        Args:
            position: Current ``(x, y)``.
            path: Remaining waypoints; the first element is the next target.
            speed: Maximum distance covered in one tick.

        Returns:
            A tuple ``(new_position, remaining_path, distance_moved)``.
        """
        x, y = int(position[0]), int(position[1])
        remaining = [(int(p[0]), int(p[1])) for p in path]
        budget = int(speed)
        moved = 0
        while budget > 0 and remaining:
            tx, ty = remaining[0]
            dx, dy = tx - x, ty - y
            if dx == 0 and dy == 0:
                remaining.pop(0)
                continue
            if dx != 0:
                step = min(budget, abs(dx))
                x += step if dx > 0 else -step
            else:
                step = min(budget, abs(dy))
                y += step if dy > 0 else -step
            budget -= step
            moved += step
        while remaining and remaining[0] == (x, y):
            remaining.pop(0)
        return (x, y), remaining, moved
