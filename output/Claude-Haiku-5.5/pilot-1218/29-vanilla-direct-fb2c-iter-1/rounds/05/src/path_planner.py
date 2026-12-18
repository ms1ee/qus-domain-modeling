"""Grid-based path planning for riders on the 8x8 street map.

The map is 800x800 units divided into 8x8 cells of 100x100 units.
Grid lines (x or y multiples of 100) are streets. Order locations are
converted to cell centers (x = 50 mod 100), so riders travel along
streets and turn at right angles.
"""

from typing import List, Tuple

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = 8
CELL_CENTER_OFFSET = 50

Point = Tuple[int, int]


def cell_center(value: int) -> int:
    """Map a coordinate in the range 0-800 to the center of its cell.

    Boundary values such as 800 are clamped into the last cell.

    Args:
        value: Raw coordinate (0-800).

    Returns:
        The center coordinate of the containing cell.
    """
    index = int(value) // CELL_SIZE
    index = max(0, min(GRID_CELLS - 1, index))
    return index * CELL_SIZE + CELL_CENTER_OFFSET


def to_cell_point(x: int, y: int) -> Point:
    """Convert raw coordinates into a cell-center grid point.

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    return (cell_center(x), cell_center(y))


def is_on_street(x: int, y: int) -> bool:
    """Return True if the point lies on a street (grid line)."""
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def _sign(value: int) -> int:
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


def path_length(points: List[Point]) -> int:
    """Return the total street length (Manhattan) of a polyline.

    Args:
        points: Ordered list of corner points.

    Returns:
        Sum of axis-aligned segment lengths.
    """
    total = 0
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        total += abs(x2 - x1) + abs(y2 - y1)
    return total


class PathPlanner:
    """Computes street-following movement and routes on the grid."""

    @staticmethod
    def is_aligned(x: int, y: int, tx: int, ty: int) -> bool:
        """Return True if the point is directly above/below or beside target.

        Args:
            x, y: Current position.
            tx, ty: Target position.
        """
        return x == tx or y == ty

    def choose_axis(self, x: int, y: int, tx: int, ty: int) -> str:
        """Pick the axis to move along for the next step.

        Riders keep moving along a street when they are already on one.
        Otherwise horizontal movement is preferred.

        Args:
            x, y: Current position.
            tx, ty: Target position (must differ from ``(x, y)``).

        Returns:
            ``'x'`` for horizontal movement or ``'y'`` for vertical movement.
        """
        dx = tx - x
        dy = ty - y
        if dx == 0:
            return "y"
        if dy == 0:
            return "x"
        # Stay on a vertical street if currently riding along one.
        if x % CELL_SIZE == 0 and y % CELL_SIZE != 0:
            return "y"
        return "x"

    def next_position(self, x: int, y: int, tx: int, ty: int,
                      speed: int) -> Point:
        """Advance up to ``speed`` units toward the target along streets.

        The rider never overshoots the target and stops exactly on it.

        Args:
            x, y: Current position.
            tx, ty: Target position.
            speed: Maximum distance covered this tick.

        Returns:
            The new ``(x, y)`` position.
        """
        remaining = int(speed)
        while remaining > 0 and (x, y) != (tx, ty):
            axis = self.choose_axis(x, y, tx, ty)
            if axis == "x":
                step = min(remaining, abs(tx - x))
                if step == 0:
                    break
                x += step if tx > x else -step
            else:
                step = min(remaining, abs(ty - y))
                if step == 0:
                    break
                y += step if ty > y else -step
            remaining -= step
        return x, y

    def plan_route(self, start: Point, target: Point) -> List[Point]:
        """Compute the street route from ``start`` to ``target``.

        Args:
            start: Starting grid point.
            target: Destination grid point.

        Returns:
            Corner points of the route, beginning with ``start`` and ending
            with ``target``.
        """
        tx, ty = target
        x, y = start
        points: List[Point] = [(x, y)]
        while (x, y) != (tx, ty):
            x, y = self.next_position(x, y, tx, ty, 1)
            points.append((x, y))
        return self.compress(points)

    @staticmethod
    def compress(points: List[Point]) -> List[Point]:
        """Keep only the start, end and direction-change points.

        Args:
            points: Dense list of unit steps.

        Returns:
            Reduced list of corner points.
        """
        if len(points) <= 2:
            return list(points)
        result = [points[0]]
        prev_dir = None
        for index in range(len(points) - 1):
            a = points[index]
            b = points[index + 1]
            direction = (_sign(b[0] - a[0]), _sign(b[1] - a[1]))
            if prev_dir is not None and direction != prev_dir:
                result.append(a)
            prev_dir = direction
        result.append(points[-1])
        return result
