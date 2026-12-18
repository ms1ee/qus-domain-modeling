"""Grid-based path planning for riders moving on the 8x8 street grid.

Streets are the grid lines located at multiples of the cell size. Riders
always travel along streets: horizontal moves happen along a horizontal
street and vertical moves along a vertical street.
"""

from typing import Iterable, List, Optional, Sequence, Tuple

from config import CELL_SIZE, MAP_SIZE

Point = Tuple[int, int]


class PathPlanner:
    """Computes street-following movement steps and route waypoints.

    Attributes:
        cell_size: Size of one grid cell in map units.
        map_size: Size of the whole map in map units.
    """

    def __init__(self, cell_size: int = CELL_SIZE, map_size: int = MAP_SIZE) -> None:
        """Create a planner for a map of ``map_size`` with ``cell_size`` cells."""
        self.cell_size = cell_size
        self.map_size = map_size

    # ------------------------------------------------------------------
    # Street helpers
    # ------------------------------------------------------------------
    def is_on_horizontal_street(self, y: int) -> bool:
        """Return True if ``y`` lies on a horizontal street (grid line)."""
        return y % self.cell_size == 0

    def is_on_vertical_street(self, x: int) -> bool:
        """Return True if ``x`` lies on a vertical street (grid line)."""
        return x % self.cell_size == 0

    def is_on_street(self, point: Point) -> bool:
        """Return True if ``point`` lies on any street."""
        x, y = point
        return self.is_on_horizontal_street(y) or self.is_on_vertical_street(x)

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    # ------------------------------------------------------------------
    # Multi-destination helpers
    # ------------------------------------------------------------------
    def nearest(self, origin: Point, candidates: Iterable[Point]) -> Optional[Point]:
        """Return the candidate closest to ``origin`` (Manhattan), or None.

        Ties are resolved in favour of the candidate that comes first.
        """
        best: Optional[Point] = None
        best_distance: Optional[int] = None
        for candidate in candidates:
            distance = self.manhattan(origin, candidate)
            if best_distance is None or distance < best_distance:
                best = candidate
                best_distance = distance
        return best

    def order_stops(self, origin: Point, stops: Sequence[Point]) -> List[Point]:
        """Order multiple stops with a greedy nearest-neighbour heuristic.

        Args:
            origin: Starting position of the rider.
            stops: Destinations that must all be visited.

        Returns:
            The stops in the suggested visiting order.
        """
        remaining = list(stops)
        ordered: List[Point] = []
        current = origin
        while remaining:
            nxt = self.nearest(current, remaining)
            if nxt is None:
                break
            ordered.append(nxt)
            remaining.remove(nxt)
            current = nxt
        return ordered

    # ------------------------------------------------------------------
    # Route planning
    # ------------------------------------------------------------------
    def plan(self, start: Point, target: Point) -> List[Point]:
        """Return an L-shaped street route (waypoints) from start to target.

        The route follows the street on which ``start`` lies first, then turns
        at a right angle onto the street that leads to ``target``.
        """
        sx, sy = start
        tx, ty = target
        if start == target:
            return [start]
        if sx == tx or sy == ty:
            return [start, target]
        corner = (tx, sy) if self.is_on_horizontal_street(sy) else (sx, ty)
        return [start, corner, target]

    def next_position(self, pos: Point, target: Point, speed: int) -> Tuple[int, int, bool]:
        """Compute the position reached after one tick of movement.

        Movement rules:
            * If the rider is directly above or below the target, it moves
              straight along the column (special case).
            * If it is on the same row as the target, it moves straight along
              the row (special case).
            * Otherwise it prefers horizontal movement along a horizontal street,
              then vertical movement along a vertical street.
            * Off-street positions are first snapped onto the nearest street.

        Args:
            pos: Current (x, y) position.
            target: Destination (x, y) position.
            speed: Maximum distance covered in this tick.

        Returns:
            A tuple ``(new_x, new_y, special_case)`` where ``special_case`` is
            True when a straight-line special movement was used.
        """
        x, y = pos
        tx, ty = target
        if (x, y) == (tx, ty):
            return x, y, False
        if x == tx:
            # Directly above or below the target: move vertically only.
            return x, self._step(y, ty, speed), True
        if y == ty:
            # Same row as the target: move horizontally only.
            return self._step(x, tx, speed), y, True
        if self.is_on_horizontal_street(y):
            return self._step(x, tx, speed), y, False
        if self.is_on_vertical_street(x):
            return x, self._step(y, ty, speed), False
        snapped = self._nearest_street(y)
        return x, self._step(y, snapped, speed), False

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _step(current: int, goal: int, speed: int) -> int:
        """Move ``current`` toward ``goal`` by at most ``speed`` units."""
        if current == goal:
            return current
        delta = goal - current
        if abs(delta) <= speed:
            return goal
        return current + speed if delta > 0 else current - speed

    def _nearest_street(self, value: int) -> int:
        """Return the nearest street coordinate to ``value`` within the map."""
        snapped = round(value / self.cell_size) * self.cell_size
        return max(0, min(self.map_size, snapped))
