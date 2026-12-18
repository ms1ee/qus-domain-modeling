"""Grid-based path planning for riders.

The city is an 800x800 unit map divided into 8x8 cells of 100x100 units.
Street lines lie at every multiple of 100 on either axis. A point is on a
street when ``x % 100 == 0`` or ``y % 100 == 0``. Restaurant and customer
locations are intersections (both coordinates are multiples of 100).

Movement policy:
    * A rider on a horizontal street moves horizontally toward the target
      column first, then turns onto the vertical street that leads to the
      target row. This produces right-angle, street-following routes.
    * A rider directly above or below (or left/right of) its target moves in
      a straight line.
    * A rider that is off the street grid (should not happen during normal
      operation) snaps to the nearest street before continuing.
"""

import logging

logger = logging.getLogger(__name__)

GRID_MAX = 800
CELL_SIZE = 100
_UNBOUNDED_BUDGET = 10 ** 12


class PathPlanner:
    """Stateless helper providing street-following movement and route data."""

    @staticmethod
    def is_street(x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line)."""
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def is_intersection(x: int, y: int) -> bool:
        """Return True if the point is a grid intersection (restaurant/customer spot)."""
        return x % CELL_SIZE == 0 and y % CELL_SIZE == 0

    @staticmethod
    def nearest_street(value: int) -> int:
        """Return the nearest street coordinate for a single axis value.

        The result is clamped to the map boundaries [0, 800].
        """
        snapped = int(round(value / CELL_SIZE)) * CELL_SIZE
        return max(0, min(snapped, GRID_MAX))

    @staticmethod
    def manhattan(a, b) -> int:
        """Return the Manhattan distance between two ``(x, y)`` points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def route_length(points) -> int:
        """Return the total travelled length along a list of corner points."""
        total = 0
        for first, second in zip(points, points[1:]):
            total += PathPlanner.manhattan(first, second)
        return total

    @staticmethod
    def next_segment(x: int, y: int, tx: int, ty: int, budget: int):
        """Advance from ``(x, y)`` toward ``(tx, ty)`` by at most ``budget`` units.

        The movement stays on streets. Horizontal movement is preferred when
        the rider is on a horizontal street; otherwise vertical movement along
        a vertical street is used.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            budget: Maximum number of units that may be travelled this step.

        Returns:
            A tuple ``(new_x, new_y, used)`` where ``used`` is the number of
            units actually travelled. ``used`` is 0 when no movement is possible.
        """
        if budget <= 0 or (x, y) == (tx, ty):
            return x, y, 0

        # Horizontal street: move along x toward the target column.
        if y % CELL_SIZE == 0 and x != tx:
            step = min(budget, abs(tx - x))
            new_x = x + step if tx > x else x - step
            return new_x, y, step

        # Vertical street: move along y toward the target row.
        if x % CELL_SIZE == 0 and y != ty:
            step = min(budget, abs(ty - y))
            new_y = y + step if ty > y else y - step
            return x, new_y, step

        # Off-street fallback: snap vertically to the nearest street row.
        if y % CELL_SIZE != 0:
            goal = PathPlanner.nearest_street(y)
            if goal == y:
                return x, y, 0
            step = min(budget, abs(goal - y))
            new_y = y + step if goal > y else y - step
            logger.warning("Rider off-street at (%s, %s); snapping toward y=%s", x, y, goal)
            return x, new_y, step

        return x, y, 0

    @staticmethod
    def route_corners(start, target) -> list:
        """Return the corner points of the street route from ``start`` to ``target``.

        The route is horizontal first (along the current street), then
        vertical onto the target column. The returned list always begins with
        ``start`` and ends with ``target``.
        """
        start = (int(start[0]), int(start[1]))
        target = (int(target[0]), int(target[1]))
        points = [start]
        current = start
        for _ in range(4):  # at most two legs plus a safety margin
            if current == target:
                break
            nx, ny, used = PathPlanner.next_segment(
                current[0], current[1], target[0], target[1], _UNBOUNDED_BUDGET
            )
            if used == 0:
                break
            current = (nx, ny)
            points.append(current)
        return points
