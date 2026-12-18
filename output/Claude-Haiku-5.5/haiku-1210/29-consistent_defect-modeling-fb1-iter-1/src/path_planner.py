"""Grid-based path planning for the food delivery dispatch simulator.

The map is an 800x800 coordinate system divided into an 8x8 grid of
100x100 cells. Input coordinates are converted to the center point of their
grid cell using ``center = (coord // 100) * 100 + 50``. Riders move along
grid lines (streets) where possible: horizontal legs first, then vertical
legs, consuming a per-tick movement budget.
"""

from typing import List, Sequence, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
GRID_SIZE = 8
CELL_SIZE = 100
CELL_CENTER_OFFSET = 50


def snap_to_cell(x: int, y: int) -> Point:
    """Convert a coordinate to the center point of its grid cell.

    Uses ``center = (coord // 100) * 100 + 50``. Values at or beyond the map
    edge (800) are mapped to the center of the last cell (750).

    Args:
        x: X coordinate in the range 0-800.
        y: Y coordinate in the range 0-800.

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    max_index = GRID_SIZE - 1
    cell_x = min(max(int(x), 0) // CELL_SIZE, max_index)
    cell_y = min(max(int(y), 0) // CELL_SIZE, max_index)
    return (
        cell_x * CELL_SIZE + CELL_CENTER_OFFSET,
        cell_y * CELL_SIZE + CELL_CENTER_OFFSET,
    )


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point.
        b: Second point.

    Returns:
        ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def densify(route: Sequence[Point], step: int = 50) -> List[Point]:
    """Expand an axis-aligned route into points spaced ``step`` apart.

    Args:
        route: Waypoints of the route (consecutive points share an axis).
        step: Spacing between generated points.

    Returns:
        List of points covering every segment of the route.
    """
    if not route:
        return []
    points: List[Point] = []
    for start, end in zip(route, route[1:]):
        (ax, ay), (bx, by) = start, end
        dist = abs(bx - ax) + abs(by - ay)
        sx = (bx > ax) - (bx < ax)
        sy = (by > ay) - (by < ay)
        for d in range(0, dist, step):
            points.append((ax + sx * d, ay + sy * d))
    points.append(route[-1])
    return points


class PathPlanner:
    """Plans and steps riders along the street grid.

    Attributes:
        grid_size: Number of cells per side (8).
        cell_size: Size of one cell in map units (100).
    """

    def __init__(self, grid_size: int = GRID_SIZE, cell_size: int = CELL_SIZE) -> None:
        """Create a planner.

        Args:
            grid_size: Number of grid cells along one axis.
            cell_size: Size of each grid cell in map units.
        """
        self.grid_size = grid_size
        self.cell_size = cell_size

    def is_street(self, x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line).

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            True when x or y is aligned with a grid line.
        """
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def next_position(
        self, x: int, y: int, target_x: int, target_y: int, speed: int
    ) -> Point:
        """Compute the position after one tick of movement toward a target.

        Movement is horizontal first, then vertical. Leftover budget after the
        horizontal leg is used for the vertical leg. A rider already in the
        target's column (directly above or below) moves only vertically.

        Args:
            x: Current X coordinate.
            y: Current Y coordinate.
            target_x: Target X coordinate.
            target_y: Target Y coordinate.
            speed: Maximum distance covered in one tick.

        Returns:
            The new ``(x, y)`` position.
        """
        budget = max(int(speed), 0)
        if x != target_x and budget > 0:
            step = min(budget, abs(target_x - x))
            x += step if target_x > x else -step
            budget -= step
        if y != target_y and budget > 0:
            step = min(budget, abs(target_y - y))
            y += step if target_y > y else -step
        return x, y

    def plan_route(self, start: Point, goal: Point) -> List[Point]:
        """Return the corner waypoints of a right-angle route from start to goal.

        The route runs horizontally to the goal's column and then vertically.
        Straight routes contain only the two endpoints.

        Args:
            start: Starting point.
            goal: Destination point.

        Returns:
            List of waypoints beginning with ``start`` and ending with ``goal``.
        """
        sx, sy = start
        gx, gy = goal
        route: List[Point] = [(sx, sy)]
        corner = (gx, sy)
        if corner != route[-1] and corner != (gx, gy):
            route.append(corner)
        if (gx, gy) != route[-1]:
            route.append((gx, gy))
        return route

    def build_route(self, points: Sequence[Point]) -> List[Point]:
        """Build one continuous route through a sequence of points.

        Used for the multi-destination path rider -> restaurant -> customer.

        Args:
            points: Ordered list of points to visit.

        Returns:
            Concatenated list of waypoints without duplicates.
        """
        if not points:
            return []
        route: List[Point] = [tuple(points[0])]
        for a, b in zip(points, points[1:]):
            for p in self.plan_route(tuple(a), tuple(b))[1:]:
                if p != route[-1]:
                    route.append(p)
        return route

    @staticmethod
    def route_length(route: Sequence[Point]) -> int:
        """Return the total Manhattan length of a route.

        Args:
            route: Waypoints of the route.

        Returns:
            Sum of Manhattan distances between consecutive waypoints.
        """
        return sum(manhattan(a, b) for a, b in zip(route, route[1:]))
