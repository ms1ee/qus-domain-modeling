"""Grid-based path planning on the 800x800 street map.

The map is divided into 8x8 cells of 100x100 units. Points whose x or y
coordinate is a multiple of 100 lie on a street, so riders always travel
along these grid lines using straight segments and right-angle turns.
"""

from typing import List, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
TRACE_STEP = 50
_MAX_TRACE_STEPS = 10000


def _sign(value: int) -> int:
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


class PathPlanner:
    """Computes street-following movement for riders.

    Special cases handled:
        * Target directly above or below the rider (same x): vertical move.
        * Target directly left or right of the rider (same y): horizontal move.
        * Rider on a street line: moves along the street before turning.
    """

    def __init__(self, map_size: int = MAP_SIZE,
                 cell_size: int = CELL_SIZE) -> None:
        """Create a planner for a square map.

        Args:
            map_size: Width and height of the map in units.
            cell_size: Size of one grid cell in units.
        """
        self.map_size = map_size
        self.cell_size = cell_size

    def in_bounds(self, x: int, y: int) -> bool:
        """Return True if the point lies inside the map."""
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_street(self, x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line)."""
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def _choose_axis(self, x: int, y: int, tx: int, ty: int) -> str:
        """Pick the axis to move along next.

        Args:
            x, y: Current position.
            tx, ty: Target position (must differ from current position).

        Returns:
            "x" for horizontal movement, "y" for vertical movement.
        """
        if x == tx:
            return "y"
        if y == ty:
            return "x"
        # Prefer continuing along the current horizontal street.
        if y % self.cell_size == 0:
            return "x"
        return "y"

    def next_position(self, x: int, y: int, tx: int, ty: int,
                      speed: int) -> Tuple[int, int, bool, int]:
        """Advance up to ``speed`` units towards the target.

        A single call may cross a corner, so a rider can turn at a grid
        intersection within the same tick.

        Args:
            x, y: Current position.
            tx, ty: Target position.
            speed: Maximum distance (Manhattan units) to move.

        Returns:
            Tuple ``(new_x, new_y, special_case, moved)`` where
            ``special_case`` is True when the rider is directly above or
            below the target and ``moved`` is the distance covered.

        Raises:
            ValueError: If the speed is not positive or a point is outside
                the map.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        if not (self.in_bounds(x, y) and self.in_bounds(tx, ty)):
            raise ValueError("coordinates are outside the map")

        cx, cy = x, y
        remaining = speed
        moved = 0
        while remaining > 0 and (cx, cy) != (tx, ty):
            if self._choose_axis(cx, cy, tx, ty) == "x":
                step = min(remaining, abs(tx - cx))
                cx += _sign(tx - cx) * step
            else:
                step = min(remaining, abs(ty - cy))
                cy += _sign(ty - cy) * step
            remaining -= step
            moved += step

        special = cx == tx and cy != ty
        return cx, cy, special, moved

    def trace(self, x: int, y: int, tx: int, ty: int,
              step: int = TRACE_STEP) -> List[Point]:
        """Return sampled positions along the route from start to target.

        Args:
            x, y: Start position.
            tx, ty: Target position.
            step: Sampling distance in units.

        Returns:
            List of points beginning with the start and ending at the target.
        """
        points: List[Point] = [(x, y)]
        cx, cy = x, y
        guard = 0
        while (cx, cy) != (tx, ty) and guard < _MAX_TRACE_STEPS:
            cx, cy, _, _ = self.next_position(cx, cy, tx, ty, step)
            points.append((cx, cy))
            guard += 1
        return points

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def route_length(self, points: List[Point]) -> int:
        """Return the total Manhattan length of a sampled route."""
        total = 0
        for prev, nxt in zip(points, points[1:]):
            total += self.manhattan(prev, nxt)
        return total
