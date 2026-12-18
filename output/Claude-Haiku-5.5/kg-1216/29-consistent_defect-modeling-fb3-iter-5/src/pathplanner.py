"""Grid-based path planning for riders on the 800x800 street map.

The map is divided into 8x8 cells of 100x100 units. Streets lie on the grid
lines, i.e. points where ``x`` or ``y`` is a multiple of the cell size.
Paths are axis-aligned, with at most one right-angle turn between two points,
and the planner prefers the turn whose segments lie on streets.
"""

import logging
from typing import List, Tuple

logger = logging.getLogger(__name__)

GRID_SIZE = 8
CELL_SIZE = 100

Point = Tuple[int, int]


class PathPlanner:
    """Computes street-following routes between two map points."""

    def __init__(self, grid_size: int = GRID_SIZE, cell_size: int = CELL_SIZE) -> None:
        """Create a planner for a grid of ``grid_size`` x ``grid_size`` cells.

        Args:
            grid_size: Number of cells per side of the map.
            cell_size: Size of one cell in map units.
        """
        self.grid_size = grid_size
        self.cell_size = cell_size

    def is_street_point(self, x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line).

        Args:
            x: X coordinate in map units.
            y: Y coordinate in map units.
        """
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_street_segment(self, a: Point, b: Point) -> bool:
        """Return True if the axis-aligned segment a-b runs along a street.

        Args:
            a: Segment start point.
            b: Segment end point.
        """
        if a[0] == b[0] and a[0] % self.cell_size == 0:
            return True
        if a[1] == b[1] and a[1] % self.cell_size == 0:
            return True
        return False

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Plan an axis-aligned route from ``start`` to ``goal``.

        The returned list contains the waypoints that follow ``start`` and
        end with ``goal``. An empty list means the rider is already there.

        Special cases:
            * Goal directly above/below or left/right of start: a straight
              line with a single waypoint.
            * Otherwise two candidate corners are evaluated. The corner whose
              segments run along streets is preferred; ties go to the
              horizontal-first route.

        Args:
            start: Current position.
            goal: Destination position.

        Returns:
            List of waypoints (excluding ``start``), ending with ``goal``.
        """
        if start == goal:
            return []
        sx, sy = start
        gx, gy = goal
        if sx == gx or sy == gy:
            return [goal]

        corner_h: Point = (gx, sy)
        corner_v: Point = (sx, gy)
        score_h = int(self.is_street_segment(start, corner_h)) + int(
            self.is_street_segment(corner_h, goal)
        )
        score_v = int(self.is_street_segment(start, corner_v)) + int(
            self.is_street_segment(corner_v, goal)
        )
        corner = corner_h if score_h >= score_v else corner_v
        logger.debug("Planned route %s -> %s via %s", start, goal, corner)
        return [corner, goal]
