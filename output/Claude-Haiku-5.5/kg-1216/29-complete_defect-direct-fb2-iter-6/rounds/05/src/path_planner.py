"""Grid-based path planning for rider movement.

The planner works on the 8x8 cell graph. Consecutive waypoints are always
horizontally or vertically adjacent cell centres, so routes follow streets
and contain only straight segments and right-angle turns.

Special cases:
    * same column / same row ("vertical" / "horizontal"): a straight-line
      route is produced directly, which covers the case where the target is
      directly above or below (or beside) the rider.
    * otherwise ("corner"): a breadth-first search returns a shortest
      Manhattan route, preferring horizontal steps first.

Deadlock and conflict avoidance: riders never block one another (they may
share a street cell), so no circular wait can form. Optional ``blocked``
cells can be supplied to route around obstacles.
"""

import logging
from collections import deque
from typing import Iterable, List, Optional, Set

import grid
from grid import Cell, Point

logger = logging.getLogger(__name__)


class PathPlanner:
    """Compute street-following waypoint routes on the 8x8 grid."""

    DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))

    def __init__(self, blocked: Optional[Iterable[Cell]] = None) -> None:
        """Create a planner.

        Args:
            blocked: Optional collection of (column, row) cells that routes
                must avoid. The goal cell is always reachable.
        """
        self.blocked: Set[Cell] = set(blocked or ())

    @staticmethod
    def classify(start: Point, goal: Point) -> str:
        """Classify the relative position of ``goal`` with respect to ``start``.

        Returns:
            "same" if both points are in the same cell, "vertical" if they
            share a column (target directly above or below), "horizontal" if
            they share a row, otherwise "corner".
        """
        start_cell = grid.point_to_cell(start)
        goal_cell = grid.point_to_cell(goal)
        if start_cell == goal_cell:
            return "same"
        if start_cell[0] == goal_cell[0]:
            return "vertical"
        if start_cell[1] == goal_cell[1]:
            return "horizontal"
        return "corner"

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Return waypoint cell centres from ``start`` to ``goal``.

        The start point itself is excluded; the goal cell centre is the last
        element. An empty list means the rider is already at the goal cell.

        Raises:
            ValueError: If the goal cannot be reached given the blocked cells.
        """
        start_cell = grid.point_to_cell(start)
        goal_cell = grid.point_to_cell(goal)
        if start_cell == goal_cell:
            return []

        cells: Optional[List[Cell]] = None
        if self.classify(start, goal) in ("vertical", "horizontal"):
            cells = self._straight_line(start_cell, goal_cell)
        if cells is None:
            cells = self._breadth_first(start_cell, goal_cell)
        return [grid.cell_to_point(cell) for cell in cells]

    def _straight_line(self, start: Cell, goal: Cell) -> Optional[List[Cell]]:
        """Return a straight street route, or None if it is blocked."""
        step_col = (goal[0] > start[0]) - (goal[0] < start[0])
        step_row = (goal[1] > start[1]) - (goal[1] < start[1])
        cells: List[Cell] = []
        current = start
        while current != goal:
            current = (current[0] + step_col, current[1] + step_row)
            if current in self.blocked and current != goal:
                return None
            cells.append(current)
        return cells

    def _breadth_first(self, start: Cell, goal: Cell) -> List[Cell]:
        """Return a shortest street route (excluding ``start``) using BFS."""
        parent = {start: None}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            if current == goal:
                break
            for d_col, d_row in self.DIRECTIONS:
                nxt = (current[0] + d_col, current[1] + d_row)
                if not (0 <= nxt[0] < grid.GRID_DIM and 0 <= nxt[1] < grid.GRID_DIM):
                    continue
                if nxt in parent:
                    continue
                if nxt in self.blocked and nxt != goal:
                    continue
                parent[nxt] = current
                queue.append(nxt)

        if goal not in parent:
            logger.error("No route from %s to %s", start, goal)
            raise ValueError(f"no route from cell {start} to cell {goal}")

        path: List[Cell] = []
        node: Optional[Cell] = goal
        while node is not None and node != start:
            path.append(node)
            node = parent[node]
        path.reverse()
        return path
