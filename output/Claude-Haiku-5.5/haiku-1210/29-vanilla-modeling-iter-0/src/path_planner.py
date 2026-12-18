"""Grid-based path planning and coordinate helpers.

The map is an 800x800 unit area divided into an 8x8 grid of 100x100 cells.
Cell centers have coordinates of the form ``k * 100 + 50``. Roads run along
grid lines (coordinates that are multiples of 100).
"""

from __future__ import annotations

import logging
import math
from typing import List, Tuple

from config import CELL_SIZE, GRID_SIZE, MAP_SIZE

logger = logging.getLogger(__name__)

Point = Tuple[int, int]
Cell = Tuple[int, int]


def clamp_coordinate(value: int) -> int:
    """Clamp a coordinate to the valid map range 0..MAP_SIZE.

    Args:
        value: Raw coordinate value.

    Returns:
        The clamped integer coordinate.
    """
    return max(0, min(MAP_SIZE, int(value)))


def cell_index(value: int) -> int:
    """Return the grid index (0..GRID_SIZE-1) for a coordinate.

    Coordinates at the upper map boundary (800) map to the last cell.

    Args:
        value: Coordinate along one axis.

    Returns:
        Cell index along that axis.
    """
    return min(clamp_coordinate(value) // CELL_SIZE, GRID_SIZE - 1)


def cell_center(value: int) -> int:
    """Return the center coordinate of the cell containing ``value``.

    Implements ``center = (value // 100) * 100 + 50``.

    Args:
        value: Coordinate along one axis.

    Returns:
        Center coordinate of the containing cell.
    """
    return cell_index(value) * CELL_SIZE + CELL_SIZE // 2


def to_grid_center(x: int, y: int) -> Point:
    """Convert raw map coordinates to the center of their grid cell.

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        ``(center_x, center_y)`` tuple.
    """
    return cell_center(x), cell_center(y)


def grid_cell_of(x: int, y: int) -> Cell:
    """Return the (grid_x, grid_y) cell index for a map point.

    Args:
        x: x coordinate.
        y: y coordinate.

    Returns:
        Tuple of cell indices.
    """
    return cell_index(x), cell_index(y)


def is_on_street(x: int, y: int) -> bool:
    """Return True if the point lies on a street (grid line).

    Args:
        x: x coordinate.
        y: y coordinate.

    Returns:
        True when x or y is aligned with a grid line.
    """
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def manhattan(ax: int, ay: int, bx: int, by: int) -> int:
    """Return the Manhattan (street-grid) distance between two points.

    Args:
        ax, ay: First point.
        bx, by: Second point.

    Returns:
        Sum of absolute axis differences.
    """
    return abs(ax - bx) + abs(ay - by)


def euclidean(ax: float, ay: float, bx: float, by: float) -> float:
    """Return the Euclidean distance between two points.

    Args:
        ax, ay: First point.
        bx, by: Second point.

    Returns:
        ``sqrt((ax-bx)^2 + (ay-by)^2)``.
    """
    return math.hypot(ax - bx, ay - by)


class PathPlanner:
    """Plans rider movement along the street grid.

    Movement is always axis-aligned (straight segments with right-angle
    turns). A rider first closes the horizontal gap, then the vertical gap.
    When a rider is directly above or below its target the horizontal gap
    is already zero, so it moves purely vertically (special case). Riders
    never block each other, so no lock-based deadlock can occur.

    Attributes:
        prefer_streets: Whether movement is restricted to street lines.
    """

    def __init__(self, prefer_streets: bool = True) -> None:
        """Create a planner.

        Args:
            prefer_streets: Keep movement on axis-aligned street segments.
        """
        self.prefer_streets = prefer_streets

    def next_step(self, x: int, y: int, tx: int, ty: int, speed: int) -> Point:
        """Compute the position after one tick of movement.

        Args:
            x, y: Current position.
            tx, ty: Target position.
            speed: Maximum units to travel this tick.

        Returns:
            New ``(x, y)`` position, never overshooting the target.
        """
        if speed <= 0:
            return x, y
        budget = speed
        nx, ny = x, y
        if nx != tx:
            delta = tx - nx
            step = min(budget, abs(delta))
            nx += step if delta > 0 else -step
            budget -= step
        if budget > 0 and ny != ty:
            delta = ty - ny
            step = min(budget, abs(delta))
            ny += step if delta > 0 else -step
        return nx, ny

    def cell_path(self, start: Cell, end: Cell) -> List[Cell]:
        """Return the cell sequence between two cells (horizontal first).

        Args:
            start: Starting grid cell.
            end: Destination grid cell.

        Returns:
            List of cells including both endpoints.
        """
        sx, sy = start
        ex, ey = end
        path = [(sx, sy)]
        step = 1 if ex > sx else -1
        x = sx
        while x != ex:
            x += step
            path.append((x, sy))
        step = 1 if ey > sy else -1
        y = sy
        while y != ey:
            y += step
            path.append((ex, y))
        return path

    def cell_route(self, points: List[Point]) -> List[Cell]:
        """Return the connected cell route through a sequence of points.

        Args:
            points: Ordered map points (e.g. rider, restaurant, customer).

        Returns:
            Ordered list of grid cells forming a connected route.
        """
        cells: List[Cell] = []
        for point in points:
            cell = grid_cell_of(*point)
            if not cells:
                cells.append(cell)
                continue
            cells.extend(self.cell_path(cells[-1], cell)[1:])
        return cells
