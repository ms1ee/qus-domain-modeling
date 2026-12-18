"""Grid-based path planning for the 800x800 delivery map.

The map is an 8x8 grid of 100x100 cells. Grid lines (streets) lie at every
multiple of 100. A point is on a street when its x or y coordinate is a
multiple of 100. Restaurants and customers are located at intersections
(both coordinates multiples of 100).
"""

from typing import List, Tuple

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE
INPUT_MIN = 0
INPUT_MAX = 1000
MAX_ROUTE_STEPS = 4 * MAP_SIZE

Point = Tuple[int, int]


class GridPoint(tuple):
    """An ``(x, y)`` grid point that also compares equal to a two-item list."""

    __slots__ = ()

    def __new__(cls, x, y):
        return super().__new__(cls, (int(x), int(y)))

    def __eq__(self, other):
        if isinstance(other, list):
            other = tuple(other)
        return tuple.__eq__(self, other)

    def __ne__(self, other):
        result = self.__eq__(other)
        if result is NotImplemented:
            return result
        return not result

    __hash__ = tuple.__hash__

    @property
    def x(self):
        """The x coordinate."""
        return self[0]

    @property
    def y(self):
        """The y coordinate."""
        return self[1]


def snap_to_cell(value: int) -> int:
    """Convert a coordinate to the top-left corner of its grid cell.

    Values are clamped to the map range so that 0 <= result <= 800.

    Args:
        value: Raw integer coordinate.

    Returns:
        The coordinate rounded down to a multiple of 100 within the map.
    """
    cell = int(value) // CELL_SIZE
    cell = min(max(cell, 0), GRID_CELLS)
    return cell * CELL_SIZE


def snap_point(x: int, y: int) -> Point:
    """Snap an ``(x, y)`` pair to grid cell corners.

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        Tuple ``(x, y)`` of snapped coordinates.
    """
    return snap_to_cell(x), snap_to_cell(y)


def is_valid_coordinate(value) -> bool:
    """Return True if ``value`` is an int within the accepted input range.

    Args:
        value: Candidate coordinate.

    Returns:
        True when the value is an integer in ``[INPUT_MIN, INPUT_MAX]``.
    """
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and INPUT_MIN <= value <= INPUT_MAX
    )


def is_street(x: int, y: int) -> bool:
    """Return True if the point lies on a street (grid line).

    Args:
        x: x coordinate.
        y: y coordinate.

    Returns:
        True when x or y is a multiple of the cell size.
    """
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point.
        b: Second point.

    Returns:
        ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _sign(value: int) -> int:
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


class PathPlanner:
    """Plans unit-step movement along streets with right-angle turns.

    Movement rules:
        * A point off the street grid first steps horizontally to the nearest
          vertical street.
        * On a horizontal street (y is a grid line) the rider moves
          horizontally toward the goal's x.
        * On a vertical street (x is a grid line) the rider moves vertically
          toward the goal's y.
        * At an intersection both directions are possible; the default
          preference is horizontal, while ``avoid_deadlock`` switches to
          vertical to route around a blocked rider.
        * Special case: when the goal is directly above or below, the rider
          moves straight along the shared column.
    """

    def next_step(self, pos: Point, goal: Point, avoid_deadlock: bool = False) -> Point:
        """Compute the next single-unit position toward ``goal``.

        Args:
            pos: Current position.
            goal: Target position.
            avoid_deadlock: When both moves are possible, prefer the vertical
                one to get around an obstacle.

        Returns:
            The next position (equal to ``pos`` when already at the goal).
        """
        x, y = pos
        gx, gy = goal
        if (x, y) == (gx, gy):
            return pos

        horizontal = y % CELL_SIZE == 0 and x != gx
        vertical = x % CELL_SIZE == 0 and y != gy

        if horizontal and vertical:
            if avoid_deadlock:
                return (x, y + _sign(gy - y))
            return (x + _sign(gx - x), y)
        if horizontal:
            return (x + _sign(gx - x), y)
        if vertical:
            return (x, y + _sign(gy - y))

        # Off-street point: step horizontally to the nearest vertical street.
        if x % CELL_SIZE != 0 and y % CELL_SIZE != 0:
            target_x = ((x + CELL_SIZE // 2) // CELL_SIZE) * CELL_SIZE
            return (x + _sign(target_x - x), y)

        # Remaining fallback: always make progress toward the goal.
        if x != gx:
            return (x + _sign(gx - x), y)
        return (x, y + _sign(gy - y))

    def route_points(self, start: Point, goal: Point) -> List[Point]:
        """Return every unit-step point from ``start`` (exclusive) to ``goal``.

        Args:
            start: Starting position.
            goal: Destination position.

        Returns:
            List of points visited in order, ending with ``goal``.
        """
        points: List[Point] = []
        current = (int(start[0]), int(start[1]))
        target = (int(goal[0]), int(goal[1]))
        while current != target and len(points) < MAX_ROUTE_STEPS:
            current = self.next_step(current, target)
            points.append(current)
        return points

    def eta_ticks(self, start: Point, goal: Point, speed: int) -> int:
        """Estimate the number of ticks needed to travel between two points.

        Args:
            start: Starting position.
            goal: Destination position.
            speed: Movement speed in units per tick.

        Returns:
            Ceiling of distance divided by speed (0 when speed is not positive).
        """
        if speed <= 0:
            return 0
        distance = manhattan(start, goal)
        return -(-distance // speed)
