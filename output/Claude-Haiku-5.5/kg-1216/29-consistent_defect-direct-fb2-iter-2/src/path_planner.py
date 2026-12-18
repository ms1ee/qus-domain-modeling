"""Grid-based path planning for the 800x800 map.

The map is divided into 8x8 cells of 100x100 units. Streets are the grid
lines: a point is on a street when its x or y coordinate is a multiple of
100. Restaurants and customers sit on street intersections. Riders only
move along streets, preferring straight lines and right-angle turns.
"""

from typing import List, Sequence, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100


class PathPlanner:
    """Pathfinding helpers for street-constrained movement."""

    MAP_SIZE = MAP_SIZE
    CELL_SIZE = CELL_SIZE

    @staticmethod
    def is_on_street(x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line).

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def is_intersection(x: int, y: int) -> bool:
        """Return True if the point is a street intersection."""
        return x % CELL_SIZE == 0 and y % CELL_SIZE == 0

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def clamp(value: int) -> int:
        """Clamp a coordinate into the map range [0, MAP_SIZE]."""
        return max(0, min(MAP_SIZE, value))

    @staticmethod
    def snap_to_street_line(value: int) -> int:
        """Return the nearest grid line (multiple of CELL_SIZE) for a value."""
        snapped = ((value + CELL_SIZE // 2) // CELL_SIZE) * CELL_SIZE
        return max(0, min(MAP_SIZE, snapped))

    @staticmethod
    def _toward(current: int, target: int, step: int) -> int:
        """Move ``current`` toward ``target`` by at most ``step``.

        Never overshoots the target.
        """
        if current < target:
            return min(current + step, target)
        if current > target:
            return max(current - step, target)
        return current

    @classmethod
    def next_position(cls, x: int, y: int, tx: int, ty: int, speed: int) -> Point:
        """Compute the position after one tick of movement toward a target.

        Movement rules:
            * On a horizontal street, move horizontally until the target
              column is reached (right-angle turns happen at intersections).
            * When in the target column (directly above or below the target),
              move vertically straight to the target.
            * Off-street positions (recovery case) first snap horizontally to
              the nearest vertical street.

        Args:
            x: Current X coordinate.
            y: Current Y coordinate.
            tx: Target X coordinate.
            ty: Target Y coordinate.
            speed: Maximum units to move in this tick (must be positive).

        Returns:
            The new ``(x, y)`` position.

        Raises:
            ValueError: If ``speed`` is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        if (x, y) == (tx, ty):
            return x, y

        if not cls.is_on_street(x, y):
            snap_x = cls.snap_to_street_line(x)
            return cls._toward(x, snap_x, speed), y

        on_horizontal = y % CELL_SIZE == 0
        if on_horizontal and x != tx:
            return cls._toward(x, tx, speed), y
        if y != ty:
            return x, cls._toward(y, ty, speed)
        return x, y

    @classmethod
    def plan_path(cls, start: Point, end: Point) -> List[Point]:
        """Return an L-shaped street path from ``start`` to ``end``.

        If ``start`` is on a horizontal street the path goes horizontally
        first, otherwise it goes vertically first, so that every segment
        runs along a street.

        Returns:
            Corner points including ``start`` and ``end`` without duplicates.
        """
        sx, sy = start
        ex, ey = end
        if sx == ex or sy == ey:
            points = [start, end]
        elif sy % CELL_SIZE == 0:
            points = [start, (ex, sy), end]
        else:
            points = [start, (sx, ey), end]

        cleaned: List[Point] = []
        for point in points:
            if not cleaned or cleaned[-1] != point:
                cleaned.append(point)
        return cleaned

    @classmethod
    def plan_route(cls, start: Point, legs: Sequence[Tuple[Point, Point]]) -> List[Point]:
        """Build one continuous route through a sequence of order legs.

        Each leg is ``(pickup, dropoff)``. The rider visits the pickup before
        the dropoff, and legs are served in the given order (multi-destination
        route, used for display and ETA estimation).

        Args:
            start: Rider's current position.
            legs: Sequence of ``(restaurant, customer)`` point pairs.

        Returns:
            Ordered list of corner points forming the route.
        """
        route: List[Point] = [start]
        current = start
        for pickup, dropoff in legs:
            for stop in (pickup, dropoff):
                segment = cls.plan_path(current, stop)
                route.extend(segment[1:])
                current = stop
        return route

    @staticmethod
    def route_length(points: Sequence[Point]) -> int:
        """Return the total Manhattan length of a polyline of points."""
        total = 0
        for a, b in zip(points, points[1:]):
            total += abs(a[0] - b[0]) + abs(a[1] - b[1])
        return total
