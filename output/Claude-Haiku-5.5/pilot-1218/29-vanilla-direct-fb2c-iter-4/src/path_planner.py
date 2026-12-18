"""Grid-based path planning for riders on the 800x800 street map.

The map is an 8x8 grid of 100x100 cells. Streets are the grid lines where
an x or y coordinate is a multiple of 100. Cell centres (e.g. 150, 250)
are where restaurants and customers are located, so the final approach to
a destination happens inside its cell.

Every unit of movement reduces the Manhattan distance to the target, so a
route is always a shortest grid path. Right-angle turns are allowed within
a tick, and a rider may continue through several waypoints in one tick.

Movement rules, applied in order for each unit of movement:

1. An off-street rider heads for the nearest street line in the direction
   of the target (on either axis), if that street is reached no later than
   the target coordinate. Otherwise it moves straight toward the target.
2. A rider on a horizontal street moves along it toward the target x.
3. A rider on a vertical street moves along it toward the target y.
4. Otherwise the remaining axis (x, then y) is covered in a straight line.
"""

from typing import List, Optional, Sequence, Tuple

GRID_CELL = 100
MAP_SIZE = 800
MAX_ROUTE_UNITS = 20000

Point = Tuple[int, int]


def _sign(value: int) -> int:
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


def nearest_street(value: int) -> int:
    """Return the closest street coordinate (multiple of 100) to ``value``.

    Args:
        value: A coordinate in the range 0-800.

    Returns:
        The nearest multiple of 100 within the map bounds.
    """
    snapped = (value + GRID_CELL // 2) // GRID_CELL * GRID_CELL
    return min(MAP_SIZE, max(0, snapped))


def _next_street(value: int, sign: int) -> Optional[int]:
    """Return the street line adjacent to an off-street coordinate.

    Args:
        value: An off-street coordinate (not a multiple of 100).
        sign: Direction of travel, positive or negative.

    Returns:
        The street coordinate in that direction, or None if none exists.
    """
    below = value // GRID_CELL * GRID_CELL
    if sign > 0:
        above = below + GRID_CELL
        return above if above <= MAP_SIZE else None
    return below if below >= 0 else None


class PathPlanner:
    """Compute street-first, shortest-path movement for riders."""

    @staticmethod
    def is_on_street(x: int, y: int) -> bool:
        """Return True when the point lies on a street grid line.

        Args:
            x: Horizontal coordinate.
            y: Vertical coordinate.
        """
        return x % GRID_CELL == 0 or y % GRID_CELL == 0

    def next_position(self, x: int, y: int, tx: int, ty: int,
                      budget: int) -> Point:
        """Advance from ``(x, y)`` toward ``(tx, ty)`` by up to ``budget``.

        Movement may turn corners within the budget. Each unit moved reduces
        the Manhattan distance to the target by exactly one.

        Args:
            x: Current horizontal coordinate.
            y: Current vertical coordinate.
            tx: Target horizontal coordinate.
            ty: Target vertical coordinate.
            budget: Maximum number of units that may be travelled.

        Returns:
            The new ``(x, y)`` position.
        """
        while budget > 0 and (x, y) != (tx, ty):
            if x % GRID_CELL != 0 and y % GRID_CELL != 0:
                # Off-street: reach a street that lies toward the target.
                options = []
                if x != tx:
                    sx = _sign(tx - x)
                    street = _next_street(x, sx)
                    if street is not None and abs(street - x) <= abs(tx - x):
                        options.append((abs(street - x), "x", sx))
                if y != ty:
                    sy = _sign(ty - y)
                    street = _next_street(y, sy)
                    if street is not None and abs(street - y) <= abs(ty - y):
                        options.append((abs(street - y), "y", sy))
                if options:
                    dist, axis, sgn = min(options)
                    step = min(budget, dist)
                elif x != tx:
                    axis, sgn = "x", _sign(tx - x)
                    step = min(budget, abs(tx - x))
                else:
                    axis, sgn = "y", _sign(ty - y)
                    step = min(budget, abs(ty - y))
            elif y % GRID_CELL == 0 and x != tx:
                # Horizontal street.
                axis, sgn = "x", _sign(tx - x)
                step = min(budget, abs(tx - x))
            elif x % GRID_CELL == 0 and y != ty:
                # Vertical street.
                axis, sgn = "y", _sign(ty - y)
                step = min(budget, abs(ty - y))
            elif x != tx:
                # Final approach along x.
                axis, sgn = "x", _sign(tx - x)
                step = min(budget, abs(tx - x))
            else:
                # Final approach along y (directly above or below target).
                axis, sgn = "y", _sign(ty - y)
                step = min(budget, abs(ty - y))

            if axis == "x":
                x += sgn * step
            else:
                y += sgn * step
            budget -= step
        return x, y

    def simulate_route(self, x: int, y: int, stops: Sequence[Point],
                       speed: int) -> Tuple[List[Point], int]:
        """Simulate visiting ``stops`` in order without changing any rider.

        The route is continuous: a rider moves through consecutive stops
        without losing the remaining movement of a tick.

        Args:
            x: Starting horizontal coordinate.
            y: Starting vertical coordinate.
            stops: Ordered destinations to visit.
            speed: Units travelled per tick (must be positive).

        Returns:
            A tuple ``(path, ticks)`` where ``path`` lists every unit-step
            position (including the start) and ``ticks`` is the number of
            ticks required, i.e. ``ceil(total_distance / speed)``.

        Raises:
            ValueError: If ``speed`` is not positive.
            RuntimeError: If the route exceeds ``MAX_ROUTE_UNITS``.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        path: List[Point] = [(x, y)]
        total = 0
        for tx, ty in stops:
            while (x, y) != (tx, ty):
                if total >= MAX_ROUTE_UNITS:
                    raise RuntimeError("route exceeds maximum distance")
                x, y = self.next_position(x, y, tx, ty, 1)
                total += 1
                path.append((x, y))
        ticks = -(-total // speed) if total else 0
        return path, ticks
