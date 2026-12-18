"""Grid-based path planning for riders on the 800x800 street map.

The map is divided into an 8x8 grid of 100x100 unit cells. Streets are the
grid lines where ``x`` or ``y`` is a multiple of 100. Restaurants and
customers are located on street intersections. Riders always move along
streets, using straight segments and right-angle turns.

Conflict handling: riders never block each other, so no path can be
blocked by another rider and deadlocks cannot occur. Riders may share a
location, which is reported but allowed.
"""

from typing import List, Sequence, Tuple

Point = Tuple[int, int]


class PathPlanner:
    """Pathfinding helper for rider movement and route visualisation.

    Attributes:
        MAP_SIZE: Side length of the coordinate system in units.
        CELL_SIZE: Side length of one grid cell in units.
        GRID_SIZE: Number of grid cells per side.
    """

    MAP_SIZE = 800
    CELL_SIZE = 100
    GRID_SIZE = 8

    def is_street(self, x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line).

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return x % self.CELL_SIZE == 0 or y % self.CELL_SIZE == 0

    def is_intersection(self, x: int, y: int) -> bool:
        """Return True if the point is a street intersection.

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return x % self.CELL_SIZE == 0 and y % self.CELL_SIZE == 0

    def is_directly_above_or_below(self, x: int, y: int, tx: int, ty: int) -> bool:
        """Return True if the rider is vertically aligned with the target.

        This is the special case where the vertical leg is the only
        remaining movement direction.

        Args:
            x: Rider X coordinate.
            y: Rider Y coordinate.
            tx: Target X coordinate.
            ty: Target Y coordinate.
        """
        return x == tx and y != ty

    def next_step(self, x: int, y: int, tx: int, ty: int) -> Point:
        """Compute the next single-unit step toward a target along streets.

        Horizontal movement is preferred while on a street row; otherwise
        vertical movement is used.

        Args:
            x: Current X coordinate.
            y: Current Y coordinate.
            tx: Target X coordinate.
            ty: Target Y coordinate.

        Returns:
            The new ``(x, y)`` position after one unit of movement.
        """
        if (x, y) == (tx, ty):
            return x, y
        if x != tx and (y % self.CELL_SIZE == 0 or y == ty):
            return x + (1 if tx > x else -1), y
        if y != ty:
            return x, y + (1 if ty > y else -1)
        return x + (1 if tx > x else -1), y

    def _leg(self, start: Point, target: Point) -> List[Point]:
        """Return the corner points of a right-angle leg from start to target.

        Args:
            start: Starting point.
            target: Destination point.

        Returns:
            List of points beginning with ``start``.
        """
        sx, sy = start
        tx, ty = target
        if start == target:
            return [start]
        if sx == tx or sy == ty:
            return [start, target]
        if self.is_street(sx, sy):
            corner = (tx, sy)
        else:
            corner = (sx, ty)
        return [start, corner, target]

    def plan_route(self, start: Sequence[int], *targets: Sequence[int]) -> List[Point]:
        """Plan a connected route through several destinations in order.

        Args:
            start: Starting position.
            targets: One or more destinations to visit in order.

        Returns:
            List of route points without consecutive duplicates.
        """
        current = (int(start[0]), int(start[1]))
        points: List[Point] = [current]
        for target in targets:
            goal = (int(target[0]), int(target[1]))
            for point in self._leg(current, goal)[1:]:
                points.append(point)
            current = goal
        return points

    @staticmethod
    def route_distance(points: Sequence[Point]) -> int:
        """Return the total Manhattan length of a route.

        Args:
            points: Route points in order.
        """
        total = 0
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            total += abs(bx - ax) + abs(by - ay)
        return total

    def grid_cell(self, x: int, y: int) -> Tuple[int, int]:
        """Return the (column, row) grid cell index containing a point.

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        limit = self.GRID_SIZE - 1
        col = min(max(x, 0) // self.CELL_SIZE, limit)
        row = min(max(y, 0) // self.CELL_SIZE, limit)
        return col, row

    def cell_center(self, x: int, y: int) -> Point:
        """Return the center point of the grid cell containing a point.

        Uses ``center_x = (grid_x // 100) * 100 + 50``.

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return (x // self.CELL_SIZE) * self.CELL_SIZE + 50, (y // self.CELL_SIZE) * self.CELL_SIZE + 50
