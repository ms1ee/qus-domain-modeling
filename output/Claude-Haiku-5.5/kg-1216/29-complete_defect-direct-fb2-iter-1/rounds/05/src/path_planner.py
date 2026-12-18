"""Grid-based path planning for the food delivery map.

The city is an 800x800 coordinate plane split into an 8x8 grid of 100x100
cells. Streets are the grid lines where x or y is a multiple of 100. Orders
are converted to cell centers, and riders travel with right-angle moves
between those centers (horizontal and vertical movement only).
"""

from typing import Iterable, List, Optional, Set, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8


class PathPlanner:
    """Pathfinding helpers for riders on the 8x8 grid."""

    @staticmethod
    def clamp_index(value: int) -> int:
        """Convert a coordinate into a clamped grid cell index.

        Args:
            value: Coordinate in units (0-800).

        Returns:
            Grid index in the range 0-7.
        """
        index = value // CELL_SIZE
        return max(0, min(GRID_SIZE - 1, index))

    @staticmethod
    def to_cell_center(x: int, y: int) -> Point:
        """Map a coordinate to the center of its grid cell.

        Uses ``center = (index // 100) * 100 + 50`` for each axis.

        Args:
            x: Horizontal coordinate (0-800).
            y: Vertical coordinate (0-800).

        Returns:
            Tuple (center_x, center_y).
        """
        cx = PathPlanner.clamp_index(x) * CELL_SIZE + CELL_SIZE // 2
        cy = PathPlanner.clamp_index(y) * CELL_SIZE + CELL_SIZE // 2
        return (cx, cy)

    @staticmethod
    def is_street_point(point: Point) -> bool:
        """Return True if the point lies on a street (grid line).

        Args:
            point: Coordinate tuple.

        Returns:
            True when x or y is a multiple of the cell size.
        """
        x, y = point
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points.

        Args:
            a: First point.
            b: Second point.

        Returns:
            Sum of absolute axis differences.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def plan(start: Point, goal: Point,
             occupied: Optional[Set[Point]] = None) -> List[Point]:
        """Plan an axis-aligned route from start to goal.

        A straight move is used when start and goal share a row or column
        (a rider directly above or below the target). Otherwise the route
        uses one right-angle corner. Between the two possible corners, the
        one not occupied by another rider is chosen to reduce path conflicts.

        Args:
            start: Current position.
            goal: Destination point.
            occupied: Points currently occupied by other riders.

        Returns:
            List of waypoints ending with ``goal``. Always non-empty.
        """
        sx, sy = start
        gx, gy = goal
        if sx == gx or sy == gy:
            return [(gx, gy)]
        occupied = occupied or set()
        horizontal_first = (gx, sy)
        vertical_first = (sx, gy)
        if horizontal_first in occupied and vertical_first not in occupied:
            corner = vertical_first
        else:
            corner = horizontal_first
        return [corner, (gx, gy)]

    @staticmethod
    def route_through(start: Point, stops: Iterable[Point],
                      occupied: Optional[Set[Point]] = None) -> List[Point]:
        """Build a continuous multi-destination path.

        Args:
            start: Starting position.
            stops: Ordered destinations to visit.
            occupied: Points currently occupied by other riders.

        Returns:
            List of points beginning with ``start``.
        """
        points: List[Point] = [start]
        current = start
        for stop in stops:
            points.extend(PathPlanner.plan(current, stop, occupied))
            current = stop
        return points

    @staticmethod
    def step(position: Point, target: Point, speed: int) -> Point:
        """Move one tick toward an axis-aligned target.

        Horizontal movement is resolved before vertical movement. The
        movement never overshoots the target.

        Args:
            position: Current position.
            target: Next waypoint (must share an axis with position).
            speed: Maximum distance in units for this tick.

        Returns:
            New position after one tick of movement.
        """
        if speed <= 0:
            return position
        x, y = position
        tx, ty = target
        if x != tx:
            delta = tx - x
            move = min(speed, abs(delta))
            return (x + move if delta > 0 else x - move, y)
        if y != ty:
            delta = ty - y
            move = min(speed, abs(delta))
            return (x, y + move if delta > 0 else y - move)
        return position
