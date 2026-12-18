"""Grid-based path planning for riders on the 800x800 street map.

The map is an 8x8 grid of 100x100 cells. Streets are the lines where x or y
is a multiple of 100. Restaurants and customers are placed on street
intersections (points where both x and y are multiples of 100). Riders always
stay on streets: when a rider is on a vertical street it moves vertically
first, otherwise it moves horizontally first, so every step is along a street.
"""

import logging
import random
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = MAP_SIZE // CELL_SIZE

Point = Tuple[int, int]


def to_int(value: object, name: str = "value") -> int:
    """Convert a value to an integer, rejecting booleans and non-integers.

    Args:
        value: Value to convert (int or integer-like string).
        name: Name used in error messages.

    Returns:
        The integer value.

    Raises:
        ValueError: If the value is not an integer.
    """
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an integer")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            pass
    raise ValueError(f"{name} must be an integer, got {value!r}")


def validate_coordinate(value: object, name: str = "coordinate") -> int:
    """Validate that a value is an integer within the map range 0-800.

    Args:
        value: Raw coordinate value.
        name: Name used in error messages.

    Returns:
        The validated integer coordinate.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    number = to_int(value, name)
    if not 0 <= number <= MAP_SIZE:
        raise ValueError(f"{name} {number} is out of range 0-{MAP_SIZE}")
    return number


def snap_to_intersection(value: int) -> int:
    """Snap a coordinate to the nearest multiple of 100 within the map.

    Args:
        value: Coordinate in the range 0-800 (other values are clamped).

    Returns:
        The nearest grid line coordinate (0, 100, ..., 800).
    """
    number = max(0, min(MAP_SIZE, int(value)))
    snapped = int(round(number / CELL_SIZE)) * CELL_SIZE
    return max(0, min(MAP_SIZE, snapped))


def cell_index(value: int) -> int:
    """Return the grid cell index (0-7) containing a coordinate.

    Args:
        value: Coordinate value.

    Returns:
        Cell index along that axis.
    """
    return min(GRID_DIM - 1, max(0, int(value)) // CELL_SIZE)


def cell_center(value: int) -> int:
    """Return the center coordinate of the grid cell containing a value.

    Args:
        value: Coordinate value.

    Returns:
        ``(value // 100) * 100 + 50``, clamped to the grid.
    """
    return cell_index(value) * CELL_SIZE + CELL_SIZE // 2


def is_road(x: int, y: int) -> bool:
    """Return True if the point lies on a street.

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        True when x or y is a multiple of 100.
    """
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def is_intersection(x: int, y: int) -> bool:
    """Return True if the point is a street intersection.

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        True when both x and y are multiples of 100.
    """
    return x % CELL_SIZE == 0 and y % CELL_SIZE == 0


def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point (x, y).
        b: Second point (x, y).

    Returns:
        ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def random_road_point() -> Point:
    """Pick a random point located on a street.

    Returns:
        An (x, y) tuple lying on a horizontal or vertical street.
    """
    if random.random() < 0.5:
        return random.randint(0, MAP_SIZE), random.randint(0, GRID_DIM) * CELL_SIZE
    return random.randint(0, GRID_DIM) * CELL_SIZE, random.randint(0, MAP_SIZE)


def _sign(value: int) -> int:
    """Return -1, 0 or 1 according to the sign of value."""
    return (value > 0) - (value < 0)


class PathPlanner:
    """Compute street-following steps and routes on the grid map."""

    def next_point(
        self,
        pos: Point,
        target: Point,
        occupancy: Optional[Dict[Point, int]] = None,
        rider_id: int = 0,
    ) -> Tuple[Point, bool]:
        """Compute the next single-unit step toward a target.

        Movement prefers streets: a rider on a vertical street continues
        vertically before turning, which keeps it on a street at all times.
        A step is withheld when the next point is occupied by a moving rider
        with a lower ID. Because only lower IDs block, waiting cannot form a
        cycle, which prevents deadlock.

        Args:
            pos: Current position.
            target: Destination position (a street intersection).
            occupancy: Mapping of point to ID of moving riders.
            rider_id: ID of the rider taking the step.

        Returns:
            A tuple ``(next_position, special_case)``. ``special_case`` is True
            when the target is directly above or below the current position.
            If the step is blocked, ``next_position`` equals ``pos``.
        """
        x, y = pos
        tx, ty = target
        if pos == target:
            return pos, False

        dx = _sign(tx - x)
        dy = _sign(ty - y)
        if x != tx and y != ty:
            if x % CELL_SIZE == 0 and y % CELL_SIZE != 0:
                nxt = (x, y + dy)
            else:
                nxt = (x + dx, y)
        elif x != tx:
            nxt = (x + dx, y)
        else:
            nxt = (x, y + dy)

        special = x == tx and y != ty
        if occupancy:
            blocker = occupancy.get(nxt)
            if blocker is not None and blocker < rider_id:
                return pos, False
        return nxt, special

    def route(self, start: Point, target: Point) -> List[Point]:
        """Compute the full street route from start to target.

        Args:
            start: Starting position.
            target: Destination position.

        Returns:
            List of points visited after ``start``, ending at ``target``.
        """
        points: List[Point] = []
        pos = start
        limit = 4 * MAP_SIZE
        while pos != target and limit > 0:
            nxt, _ = self.next_point(pos, target)
            if nxt == pos:
                break
            points.append(nxt)
            pos = nxt
            limit -= 1
        return points

    def route_multi(self, start: Point, stops: Iterable[Point]) -> List[Point]:
        """Compute one continuous route through several destinations in order.

        Args:
            start: Starting position.
            stops: Ordered destinations, for example restaurant then customer.

        Returns:
            List of points visited after ``start`` through all stops.
        """
        points: List[Point] = []
        pos = start
        for stop in stops:
            points.extend(self.route(pos, stop))
            pos = stop
        return points

    def path_length(self, start: Point, target: Point) -> int:
        """Return the street distance between two points.

        Args:
            start: Starting position.
            target: Destination position.

        Returns:
            Length of an axis-aligned street route.
        """
        return manhattan(start, target)
