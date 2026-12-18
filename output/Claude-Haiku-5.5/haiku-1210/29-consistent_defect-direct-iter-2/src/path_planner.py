"""Grid-based path planning for the food delivery dispatch simulator.

The map is an 800x800 coordinate system divided into 8x8 cells of 100x100
units. Grid lines (points whose x or y is a multiple of 100) are streets.
Points where both coordinates are multiples of 100 are intersections and
serve as restaurant / customer locations. Riders always move along streets,
making right-angle turns at intersections.
"""

import logging
from typing import Iterable, List, Sequence, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
GRID_CELL = 100
DISPLAY_STEP = 50

logger = logging.getLogger(__name__)


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point as (x, y).
        b: Second point as (x, y).

    Returns:
        The sum of absolute coordinate differences.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def is_street(point: Point) -> bool:
    """Return True if the point lies on a street (a grid line).

    Args:
        point: Point as (x, y).

    Returns:
        True when x or y is a multiple of the grid cell size.
    """
    x, y = point
    return x % GRID_CELL == 0 or y % GRID_CELL == 0


def _step_towards(current: int, target: int, speed: int) -> int:
    """Move a single coordinate towards a target without overshooting.

    Args:
        current: Current coordinate value.
        target: Target coordinate value.
        speed: Maximum step size.

    Returns:
        The new coordinate value after one step.
    """
    delta = target - current
    if delta == 0:
        return current
    step = min(speed, abs(delta))
    return current + step if delta > 0 else current - step


class PathPlanner:
    """Computes single-tick movement and multi-stop routes on the street grid."""

    def next_position(
        self,
        x: int,
        y: int,
        target: Point,
        speed: int,
        occupied: Iterable[Point] = (),
        allow_block: bool = False,
    ) -> Tuple[int, int, bool]:
        """Compute the rider's position after one tick of movement.

        Movement prefers the street the rider is currently on. When the rider
        is directly above or below the target (same x), it moves vertically
        and the special case flag is raised. Cells occupied by other riders
        are avoided unless ``allow_block`` is set (used to break deadlocks).

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            target: Destination point as (x, y).
            speed: Movement distance per tick.
            occupied: Points currently occupied by other riders.
            allow_block: If True, ignore occupancy to avoid deadlock.

        Returns:
            A tuple (new_x, new_y, special_case). If the rider is blocked,
            the original position is returned.
        """
        tx, ty = target
        if (x, y) == (tx, ty):
            return x, y, False

        special = x == tx
        occupied_set = set(occupied)
        for nx, ny in self._candidates(x, y, tx, ty, speed):
            if (nx, ny) == (x, y):
                continue
            if allow_block or (nx, ny) == (tx, ty) or (nx, ny) not in occupied_set:
                return nx, ny, special

        logger.debug("Rider at (%s, %s) is blocked towards %s", x, y, target)
        return x, y, special

    @staticmethod
    def _candidates(x: int, y: int, tx: int, ty: int, speed: int) -> List[Point]:
        """Return candidate next positions in priority order.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            speed: Movement distance per tick.

        Returns:
            Ordered list of candidate (x, y) positions.
        """
        if x == tx:
            # Directly above or below the target: special vertical movement.
            return [(x, _step_towards(y, ty, speed))]
        if y == ty:
            # Directly left or right of the target: straight horizontal move.
            return [(_step_towards(x, tx, speed), y)]

        horizontal = (_step_towards(x, tx, speed), y)
        vertical = (x, _step_towards(y, ty, speed))
        # Stay on the street the rider is currently travelling along.
        if y % GRID_CELL == 0:
            return [horizontal, vertical]
        return [vertical, horizontal]

    @staticmethod
    def route_points(start: Point, stops: Sequence[Point]) -> List[Point]:
        """Build a right-angle polyline visiting the stops in order.

        Args:
            start: Starting point as (x, y).
            stops: Ordered stop points (restaurants and customers).

        Returns:
            List of corner and stop points forming the route.
        """
        points: List[Point] = [start]
        current = start
        for stop in stops:
            if stop == current:
                continue
            if current[0] != stop[0] and current[1] != stop[1]:
                if current[1] % GRID_CELL == 0:
                    corner = (stop[0], current[1])
                else:
                    corner = (current[0], stop[1])
                points.append(corner)
            points.append(stop)
            current = stop
        return points

    @staticmethod
    def route_length(points: Sequence[Point]) -> int:
        """Return the total Manhattan length of a polyline.

        Args:
            points: Polyline points.

        Returns:
            Sum of segment lengths.
        """
        return sum(manhattan(a, b) for a, b in zip(points, points[1:]))

    @staticmethod
    def densify(points: Sequence[Point], step: int = DISPLAY_STEP) -> List[Point]:
        """Expand an axis-aligned polyline into points spaced ``step`` apart.

        Args:
            points: Polyline corner points.
            step: Spacing between generated points.

        Returns:
            Dense list of points along the polyline.
        """
        if not points:
            return []
        dense: List[Point] = [points[0]]
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            x, y = x0, y0
            while (x, y) != (x1, y1):
                if x != x1:
                    x = _step_towards(x, x1, step)
                else:
                    y = _step_towards(y, y1, step)
                dense.append((x, y))
        return dense
