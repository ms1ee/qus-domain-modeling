"""Grid-based path planning for riders on the 800x800 street map.

The map is divided into 100x100 unit cells. Streets lie on grid lines, that
is, on points where x or y is a multiple of 100. Riders always move along
streets:

* A rider that starts off the street network (both coordinates mid-block,
  e.g. a cell-center spawn point) first steps onto the nearest horizontal
  street in the direction of its target.
* If the rider is directly above or below the target (same x), it moves
  vertically along that street (special case).
* If the rider is on a horizontal street, it travels horizontally until it
  reaches the target column, then turns onto the vertical street.
* If the rider is mid-block on a vertical street, it continues along that
  street toward the target row.

Because movement never leaves the street network, riders never stop on
non-road points. Riders do not block each other, so no deadlock can occur.
"""

from typing import List, Sequence, Tuple

Point = Tuple[int, int]

CELL_SIZE = 100
MAP_SIZE = 800
DEFAULT_SPEED = 10
MAX_STEPS = 100000


def is_on_street(point: Point) -> bool:
    """Return True if the point lies on a street (a grid line).

    Args:
        point: (x, y) coordinate.

    Returns:
        True when x or y is a multiple of the cell size.
    """
    x, y = point
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def _toward(current: int, target: int, speed: int) -> int:
    """Return the signed step along one axis, limited by speed and distance.

    Args:
        current: Current coordinate on the axis.
        target: Target coordinate on the axis.
        speed: Maximum step size.

    Returns:
        A signed integer step (0 if already at target).
    """
    diff = target - current
    if diff == 0:
        return 0
    step = min(speed, abs(diff))
    return step if diff > 0 else -step


def _nearest_street_y(y: int, target_y: int) -> int:
    """Return the horizontal street just above or below ``y`` toward ``target_y``.

    Args:
        y: Current mid-block y coordinate.
        target_y: Target y coordinate.

    Returns:
        The grid-line y coordinate to step onto.
    """
    if target_y < y:
        return (y // CELL_SIZE) * CELL_SIZE
    return ((y + CELL_SIZE - 1) // CELL_SIZE) * CELL_SIZE


class PathPlanner:
    """Computes street-following movement for riders."""

    @staticmethod
    def next_position(current: Point, target: Point, speed: int) -> Point:
        """Compute the rider's position after one tick of movement.

        Args:
            current: Current (x, y) position of the rider.
            target: (x, y) destination.
            speed: Distance the rider may travel in one tick.

        Returns:
            The new (x, y) position.

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be a positive integer")
        x, y = current
        tx, ty = target
        if (x, y) == (tx, ty):
            return (x, y)
        # Off the street network (cell-center spawn): reach the nearest street first.
        if x % CELL_SIZE != 0 and y % CELL_SIZE != 0:
            street_y = _nearest_street_y(y, ty)
            return (x, y + _toward(y, street_y, speed))
        # Special case: directly above or below the target.
        if x == tx:
            return (x, y + _toward(y, ty, speed))
        # Directly left or right of the target.
        if y == ty:
            return (x + _toward(x, tx, speed), y)
        # On a horizontal street: travel along it toward the target column.
        if y % CELL_SIZE == 0:
            return (x + _toward(x, tx, speed), y)
        # Mid-block on a vertical street: continue along it.
        return (x, y + _toward(y, ty, speed))

    @classmethod
    def plan_segment(cls, start: Point, target: Point, speed: int = DEFAULT_SPEED) -> List[Point]:
        """Return every position visited from ``start`` to ``target``.

        Args:
            start: Starting (x, y) position.
            target: Destination (x, y) position.
            speed: Movement speed in units per tick.

        Returns:
            List of positions including start and target.

        Raises:
            RuntimeError: If the path does not converge.
        """
        points = [start]
        current = start
        for _ in range(MAX_STEPS):
            if current == target:
                return points
            current = cls.next_position(current, target, speed)
            points.append(current)
        raise RuntimeError("path planning did not converge")

    @classmethod
    def plan_route(cls, start: Point, stops: Sequence[Point],
                   speed: int = DEFAULT_SPEED) -> List[Point]:
        """Plan a continuous route visiting ``stops`` in order.

        Args:
            start: Starting (x, y) position.
            stops: Ordered list of (x, y) destinations (multi-destination path).
            speed: Movement speed in units per tick.

        Returns:
            The concatenated list of visited positions.
        """
        points = [start]
        current = start
        for stop in stops:
            segment = cls.plan_segment(current, stop, speed)
            points.extend(segment[1:])
            current = stop
        return points

    @classmethod
    def count_ticks(cls, start: Point, stops: Sequence[Point],
                    speed: int = DEFAULT_SPEED) -> int:
        """Estimate the number of movement ticks needed to visit ``stops``.

        Args:
            start: Starting (x, y) position.
            stops: Ordered destinations.
            speed: Movement speed in units per tick.

        Returns:
            Number of movement steps.
        """
        return len(cls.plan_route(start, stops, speed)) - 1
