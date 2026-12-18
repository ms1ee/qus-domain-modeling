"""Grid-based path planning for riders on the 8x8 street grid.

The map is 800x800 units divided into 100x100 cells. Street lines lie at
multiples of 100 (a point is on a road when ``x % 100 == 0`` or
``y % 100 == 0``). Restaurant and customer locations are street
intersections (both coordinates are multiples of 100). Riders always move
along streets using horizontal and vertical segments with right-angle turns.
"""

import random

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE
HALF_CELL = CELL_SIZE // 2


class PathPlanner:
    """Pure path-planning helpers.

    All methods are static or class methods so the planner holds no state.
    """

    @staticmethod
    def is_on_road(x: int, y: int) -> bool:
        """Return True if the point lies on a street line."""
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def cell_center(x: int, y: int) -> tuple:
        """Return the centre point of the grid cell containing ``(x, y)``.

        Uses ``center = (grid // 100) * 100 + 50`` and clamps the result to
        the map so that coordinate 800 maps to the last cell.
        """
        cx = min((x // CELL_SIZE) * CELL_SIZE + HALF_CELL, MAP_SIZE - HALF_CELL)
        cy = min((y // CELL_SIZE) * CELL_SIZE + HALF_CELL, MAP_SIZE - HALF_CELL)
        return cx, cy

    @staticmethod
    def intersections() -> list:
        """Return all street intersections (9x9 lattice of integer hundreds)."""
        return [
            (i * CELL_SIZE, j * CELL_SIZE)
            for i in range(GRID_CELLS + 1)
            for j in range(GRID_CELLS + 1)
        ]

    @classmethod
    def random_road_point(cls, rng=None) -> tuple:
        """Pick a random road location (a street intersection).

        Args:
            rng: Optional random generator with a ``choice`` method.

        Returns:
            Tuple ``(x, y)`` on a street.
        """
        chooser = rng if rng is not None else random
        return chooser.choice(cls.intersections())

    @staticmethod
    def manhattan(a: tuple, b: tuple) -> int:
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def advance(position: tuple, target: tuple, budget: int) -> tuple:
        """Move one step of at most ``budget`` units toward ``target``.

        Movement rules (all keep the rider on a street):

        * Directly above or below the target (same x): move vertically.
        * Directly left or right of the target (same y): move horizontally.
        * Rider on a vertical street (x is a multiple of 100): move vertically
          first, arriving at the target's row which is a horizontal street.
        * Otherwise the rider is on a horizontal street: move horizontally
          first, arriving at the target's column which is a vertical street.

        Args:
            position: Current ``(x, y)``.
            target: Destination ``(x, y)``.
            budget: Maximum units that may be travelled in this call.

        Returns:
            Tuple ``(new_position, used_units)``.
        """
        x, y = position
        tx, ty = target
        if (x, y) == (tx, ty) or budget <= 0:
            return position, 0

        if x == tx:
            vertical = True
        elif y == ty:
            vertical = False
        else:
            vertical = x % CELL_SIZE == 0

        if vertical:
            dist = abs(ty - y)
            step = min(budget, dist)
            new_y = y + step if ty > y else y - step
            return (x, new_y), step

        dist = abs(tx - x)
        step = min(budget, dist)
        new_x = x + step if tx > x else x - step
        return (new_x, y), step

    @staticmethod
    def plan_path(start: tuple, target: tuple) -> list:
        """Return the list of corner points from ``start`` to ``target``.

        The path is the same route that ``advance`` would follow, so the
        drawn route matches the actual movement of a rider.

        Args:
            start: Starting ``(x, y)``.
            target: Destination ``(x, y)``.

        Returns:
            List of points starting with ``start`` and ending with ``target``.
        """
        x, y = start
        tx, ty = target
        points = [tuple(start)]
        if x == tx or y == ty:
            if tuple(start) != tuple(target):
                points.append(tuple(target))
            return points
        corner = (x, ty) if x % CELL_SIZE == 0 else (tx, y)
        points.append(corner)
        points.append(tuple(target))
        return points

    @classmethod
    def path_length(cls, points: list) -> int:
        """Return the total travelled distance along a list of points."""
        total = 0
        for a, b in zip(points, points[1:]):
            total += cls.manhattan(a, b)
        return total
