"""Grid-based path planning for riders on the 800x800 street map.

The map is an 8x8 grid of 100x100 cells. Streets are the grid lines where
an x or y coordinate is a multiple of 100. Cell centres (e.g. 150, 250)
are where restaurants and customers are located, so the final approach to
a destination happens inside its cell.

Movement rules, applied in order each step:

1. A rider that is off-street snaps to the nearest street line (the axis
   that is closest to a street is moved first).
2. A rider on a horizontal street moves along it toward the target x.
3. A rider on a vertical street moves along it toward the target y.
4. Otherwise the remaining axis (x, then y) is covered in a straight line.

This favours street travel, supports straight-line and right-angle
movement, and handles riders that are directly above or below a target.
Every rule makes strictly positive progress, so routes always terminate.
"""

from typing import List, Sequence, Tuple

GRID_CELL = 100
MAP_SIZE = 800
MAX_ROUTE_TICKS = 5000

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


class PathPlanner:
    """Compute street-first movement for riders on the grid map."""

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

        The movement may turn corners within a single tick as long as the
        distance budget allows it.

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
                # Off-street: move to the nearest street line first.
                nx, ny = nearest_street(x), nearest_street(y)
                dx, dy = abs(nx - x), abs(ny - y)
                if dy <= dx:
                    step = min(budget, dy)
                    y += _sign(ny - y) * step
                else:
                    step = min(budget, dx)
                    x += _sign(nx - x) * step
            elif y % GRID_CELL == 0 and x != tx:
                # Horizontal street.
                step = min(budget, abs(tx - x))
                x += _sign(tx - x) * step
            elif x % GRID_CELL == 0 and y != ty:
                # Vertical street.
                step = min(budget, abs(ty - y))
                y += _sign(ty - y) * step
            elif x != tx:
                # Final approach along x.
                step = min(budget, abs(tx - x))
                x += _sign(tx - x) * step
            else:
                # Final approach along y (directly above or below target).
                step = min(budget, abs(ty - y))
                y += _sign(ty - y) * step
            budget -= step
        return x, y

    def simulate_route(self, x: int, y: int, stops: Sequence[Point],
                       speed: int) -> Tuple[List[Point], int]:
        """Simulate visiting ``stops`` in order without changing any rider.

        Args:
            x: Starting horizontal coordinate.
            y: Starting vertical coordinate.
            stops: Ordered destinations to visit.
            speed: Units travelled per tick (must be positive).

        Returns:
            A tuple ``(path, ticks)`` where ``path`` lists every visited
            position (including the start) and ``ticks`` is the number of
            ticks required.

        Raises:
            ValueError: If ``speed`` is not positive.
            RuntimeError: If the route exceeds ``MAX_ROUTE_TICKS``.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        path: List[Point] = [(x, y)]
        ticks = 0
        for tx, ty in stops:
            while (x, y) != (tx, ty):
                if ticks >= MAX_ROUTE_TICKS:
                    raise RuntimeError("route exceeds maximum tick count")
                x, y = self.next_position(x, y, tx, ty, speed)
                ticks += 1
                path.append((x, y))
        return path, ticks
