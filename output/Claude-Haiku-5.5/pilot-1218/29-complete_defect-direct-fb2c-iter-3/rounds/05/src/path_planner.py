"""Grid-based path planning for the 8x8 dispatch map.

The city is an 8x8 grid of 100x100 unit cells. Cells whose column or row
index is even are streets; cells where both indices are odd are blocks.
Movement is axis-aligned (horizontal and vertical only, with right-angle
turns). When a rider and its target differ in both axes, the planner picks
the L-shaped route whose corner lies on a street, so routes prefer streets.
A target directly above or below (same column) or beside (same row) the
rider is reached with a straight move and flagged as a special case.
"""

from typing import List, Tuple

from config import CELL_SIZE, GRID_SIZE

Point = Tuple[int, int]
Cell = Tuple[int, int]

HALF_CELL = CELL_SIZE // 2


def clamp_index(value: int) -> int:
    """Convert a coordinate in units to a grid index clamped to the map.

    Args:
        value: Coordinate in units (0-800).

    Returns:
        Grid index in the range 0..GRID_SIZE-1.
    """
    return max(0, min(GRID_SIZE - 1, value // CELL_SIZE))


def to_cell_index(x: int, y: int) -> Cell:
    """Return the grid cell ``(column, row)`` containing point ``(x, y)``."""
    return clamp_index(x), clamp_index(y)


def cell_center(gx: int, gy: int) -> Point:
    """Return the centre point (in units) of grid cell ``(gx, gy)``.

    Implements ``center = (grid // 100) * 100 + 50`` per axis.
    """
    return gx * CELL_SIZE + HALF_CELL, gy * CELL_SIZE + HALF_CELL


def to_cell_center(x: int, y: int) -> Point:
    """Snap raw coordinates to the centre of the cell that contains them."""
    return cell_center(*to_cell_index(x, y))


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def is_street_cell(gx: int, gy: int) -> bool:
    """Return True when the cell lies on a street (even column or row)."""
    return gx % 2 == 0 or gy % 2 == 0


def is_street_point(point: Point) -> bool:
    """Return True when the point lies on a street cell."""
    return is_street_cell(*to_cell_index(*point))


class PathPlanner:
    """Computes axis-aligned, street-preferring routes across the grid."""

    @staticmethod
    def plan(start: Point, goal: Point) -> Tuple[List[Point], bool]:
        """Plan a route from ``start`` to ``goal``.

        Riders may share positions, so no reservation is needed and the
        planner cannot produce deadlocks between riders.

        Args:
            start: Current position in units.
            goal: Target position in units.

        Returns:
            A tuple ``(waypoints, special_case)``. ``waypoints`` is the
            ordered list of points to visit (the goal is always last, and
            the start is excluded). ``special_case`` is True when the goal
            is directly above or below the start (same column).
        """
        if start == goal:
            return [], False

        sx, sy = start
        gx, gy = goal
        if sx == gx:
            # Directly above or below: straight vertical move.
            return [goal], True
        if sy == gy:
            # Same row: straight horizontal move.
            return [goal], False

        corner_h = (gx, sy)  # horizontal first, then vertical
        corner_v = (sx, gy)  # vertical first, then horizontal
        if is_street_point(corner_h) or not is_street_point(corner_v):
            corner = corner_h
        else:
            corner = corner_v
        return [corner, goal], False
