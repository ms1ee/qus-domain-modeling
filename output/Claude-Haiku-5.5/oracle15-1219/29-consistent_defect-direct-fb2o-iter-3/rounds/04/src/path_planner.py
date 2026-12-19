"""Grid-based path planning for riders moving along the street network.

The map is 800x800 units divided into 100x100 cells. Streets are the grid
lines, i.e. coordinates that are multiples of 100. Restaurants and customers
sit on street intersections. Riders move along streets. A rider that starts
off a street first moves to the nearest street. When both axes differ,
horizontal movement along the current street is preferred before turning,
which yields right-angle routes.
"""

import logging
from typing import List, Sequence, Tuple

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = 8
DISPLAY_STEP = 50

Point = Tuple[int, int]


def snap_to_cell(value: int) -> int:
    """Convert a coordinate to the top-left corner of its grid cell.

    Values outside 0-800 are clamped to the map boundary first.

    Args:
        value: Integer coordinate.

    Returns:
        A multiple of CELL_SIZE in the range 0-700.

    Raises:
        TypeError: If ``value`` is not an integer.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate must be an integer, got {value!r}")
    clamped = max(0, min(value, MAP_SIZE))
    index = min(clamped // CELL_SIZE, GRID_CELLS - 1)
    return index * CELL_SIZE


def is_on_street(x: int, y: int) -> bool:
    """Return True if the point lies on a street (a grid line).

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        True when x or y is a multiple of CELL_SIZE.
    """
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def is_intersection(x: int, y: int) -> bool:
    """Return True if the point is a street intersection.

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        True when both coordinates are multiples of CELL_SIZE.
    """
    return x % CELL_SIZE == 0 and y % CELL_SIZE == 0


class PathPlanner:
    """Computes street-constrained movement for riders."""

    def next_position(self, x: int, y: int, tx: int, ty: int, speed: int) -> Point:
        """Advance a position towards a target by up to ``speed`` units.

        Movement is performed one unit at a time. A point that is off every
        street first moves vertically to the nearest horizontal street.
        Horizontal movement is allowed while the rider is on a horizontal
        street, and vertical movement while it is on a vertical street.
        Movement stops early when the target is reached.

        Args:
            x: Current X coordinate.
            y: Current Y coordinate.
            tx: Target X coordinate (a street intersection).
            ty: Target Y coordinate (a street intersection).
            speed: Maximum number of units to move in this tick.

        Returns:
            The new ``(x, y)`` position.
        """
        remaining = int(speed)
        while remaining > 0 and (x, y) != (tx, ty):
            if x != tx and y % CELL_SIZE == 0:
                x += 1 if tx > x else -1
            elif y != ty and x % CELL_SIZE == 0:
                y += 1 if ty > y else -1
            elif x % CELL_SIZE != 0 and y % CELL_SIZE != 0:
                base = (y // CELL_SIZE) * CELL_SIZE
                street_y = base if y - base <= CELL_SIZE // 2 else base + CELL_SIZE
                y += 1 if street_y > y else -1
            else:
                logger.warning(
                    "Position (%s, %s) cannot reach target (%s, %s)",
                    x, y, tx, ty,
                )
                break
            remaining -= 1
        return x, y

    def plan_segment(self, start: Point, target: Point) -> List[Point]:
        """Plan an axis-aligned street route between two points.

        The route turns once at a corner chosen so that every leg lies on a
        street. Points are sampled every DISPLAY_STEP units.

        Args:
            start: Starting point.
            target: Destination point (a street intersection).

        Returns:
            Ordered list of points, starting with ``start`` and ending with
            ``target``.
        """
        sx, sy = start
        tx, ty = target
        corner = (tx, sy) if sy % CELL_SIZE == 0 else (sx, ty)
        points: List[Point] = [(sx, sy)]
        points.extend(self._line((sx, sy), corner))
        points.extend(self._line(corner, (tx, ty)))
        return points

    def plan_route(self, start: Point, stops: Sequence[Point]) -> List[Point]:
        """Plan a continuous route through several stops in order.

        Args:
            start: Starting point.
            stops: Ordered destinations (for example restaurant then customer).

        Returns:
            A single list of points covering all legs without duplicates.
        """
        points: List[Point] = [start]
        current = start
        for stop in stops:
            points.extend(self.plan_segment(current, stop)[1:])
            current = stop
        return points

    @staticmethod
    def _line(a: Point, b: Point) -> List[Point]:
        """Sample an axis-aligned line from ``a`` (exclusive) to ``b`` (inclusive).

        Args:
            a: Line start.
            b: Line end, which must share an axis with ``a``.

        Returns:
            Sampled points on the line.
        """
        (ax, ay), (bx, by) = a, b
        points: List[Point] = []
        if ax != bx:
            step = DISPLAY_STEP if bx > ax else -DISPLAY_STEP
            x = ax
            while x != bx:
                x += step
                if (step > 0 and x > bx) or (step < 0 and x < bx):
                    x = bx
                points.append((x, ay))
        elif ay != by:
            step = DISPLAY_STEP if by > ay else -DISPLAY_STEP
            y = ay
            while y != by:
                y += step
                if (step > 0 and y > by) or (step < 0 and y < by):
                    y = by
                points.append((ax, y))
        return points
