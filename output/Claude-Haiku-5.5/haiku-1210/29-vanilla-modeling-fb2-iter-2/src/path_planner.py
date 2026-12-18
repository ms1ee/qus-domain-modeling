"""Grid map definitions and grid-based path planning.

The map is 800x800 units, split into an 8x8 grid of 100x100 cells.
Lines whose x or y coordinate is a multiple of 100 are streets.
Cell centers (x and y both ending in 50) are restaurant/customer locations.
Paths are computed on a 50-unit lattice so that every step lies on a street
except the final approach into a cell center.
"""

from __future__ import annotations

import logging
from collections import deque
from typing import List, Sequence, Tuple

logger = logging.getLogger(__name__)

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = 8
LATTICE_STEP = 50
_DIRECTIONS = (
    (LATTICE_STEP, 0),
    (0, LATTICE_STEP),
    (-LATTICE_STEP, 0),
    (0, -LATTICE_STEP),
)


def clamp_coord(value: float) -> int:
    """Clamp a coordinate into the valid map range ``[0, MAP_SIZE]``.

    Args:
        value: Raw coordinate value.

    Returns:
        Integer coordinate within the map bounds.
    """
    return max(0, min(MAP_SIZE, int(round(value))))


def grid_center(value: float) -> int:
    """Convert a coordinate to the center of its grid cell.

    Implements ``center = (grid_index) * 100 + 50`` where
    ``grid_index = min(value // 100, 7)`` so that the boundary value 800
    maps into the last cell instead of producing an out-of-range center.

    Args:
        value: Input coordinate (0-800).

    Returns:
        Center coordinate of the containing cell (50, 150, ..., 750).
    """
    v = clamp_coord(value)
    index = min(v // CELL_SIZE, GRID_DIMENSION - 1)
    return index * CELL_SIZE + CELL_SIZE // 2


def is_street_point(x: int, y: int) -> bool:
    """Return True when the point lies on a street (grid line).

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        True if x or y is a multiple of the cell size.
    """
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def snap_to_lattice(value: float) -> int:
    """Round a coordinate to the nearest 50-unit lattice value.

    Args:
        value: Raw coordinate.

    Returns:
        Lattice-aligned coordinate within the map bounds.
    """
    return clamp_coord(round(value / LATTICE_STEP) * LATTICE_STEP)


def nearest_street_line(value: float) -> int:
    """Return the nearest street line (multiple of 100) for a coordinate.

    Args:
        value: Raw coordinate.

    Returns:
        Street coordinate within the map bounds.
    """
    return max(0, min(MAP_SIZE, int(round(value / CELL_SIZE)) * CELL_SIZE))


class GridCell:
    """One cell of the 8x8 map.

    Attributes:
        grid_x: Column index (0-7).
        grid_y: Row index (0-7).
        is_street: Whether the cell interior is a street (False for blocks).
        is_location: Whether the cell center is a restaurant/customer location.
    """

    def __init__(self, grid_x: int, grid_y: int, is_street: bool = False,
                 is_location: bool = True) -> None:
        self.grid_x = grid_x
        self.grid_y = grid_y
        self.is_street = is_street
        self.is_location = is_location

    @property
    def center(self) -> Point:
        """Return the center point of this cell."""
        return (self.grid_x * CELL_SIZE + CELL_SIZE // 2,
                self.grid_y * CELL_SIZE + CELL_SIZE // 2)


class GridMap:
    """The 800x800 simulated map divided into an 8x8 cell grid.

    Attributes:
        map_size: Width/height of the map in units.
        cell_size: Width/height of one cell in units.
        grid_dimension: Number of cells per row/column.
        cells: 2D list indexed as ``cells[grid_x][grid_y]``.
    """

    def __init__(self, map_size: int = MAP_SIZE, cell_size: int = CELL_SIZE) -> None:
        self.map_size = map_size
        self.cell_size = cell_size
        self.grid_dimension = map_size // cell_size
        self.cells = [[GridCell(gx, gy) for gy in range(self.grid_dimension)]
                      for gx in range(self.grid_dimension)]

    def in_bounds(self, x: int, y: int) -> bool:
        """Return True when the point lies inside the map."""
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def cell_at(self, x: int, y: int) -> GridCell:
        """Return the cell containing point ``(x, y)``."""
        gx = min(x // self.cell_size, self.grid_dimension - 1)
        gy = min(y // self.cell_size, self.grid_dimension - 1)
        return self.cells[gx][gy]

    def is_street(self, x: int, y: int) -> bool:
        """Return True when ``(x, y)`` is an in-bounds street point."""
        return self.in_bounds(x, y) and is_street_point(x, y)


class PathPlanner:
    """Grid-based path planner that prefers streets.

    Special case: when the rider is directly above/below or left/right of the
    target (shared x or shared y), the rider moves in a straight line to it.

    Otherwise a rider that is off the streets first moves a single axis onto
    the nearest street line, then travels along that street to the 50-unit
    lattice. From the lattice a breadth-first search runs over street points
    only (plus the start and goal endpoints), so routes follow streets and make
    right-angle turns. Riders never block each other, so no deadlock can occur.

    Attributes:
        grid_size: Grid dimension used by the map (8).
        street_priority: Whether street-only routing is enforced.
    """

    def __init__(self, grid_size: int = GRID_DIMENSION, street_priority: bool = True) -> None:
        self.grid_size = grid_size
        self.street_priority = street_priority

    @staticmethod
    def is_special_case(position: Point, target: Point) -> bool:
        """Return True when the rider is directly above/below or left/right of the target.

        Such positions are handled with straight-line movement along the shared line.
        """
        return position[0] == target[0] or position[1] == target[1]

    def plan(self, start: Sequence[int], goal: Sequence[int]) -> List[Point]:
        """Compute waypoints from ``start`` to ``goal``.

        Args:
            start: Current ``(x, y)`` position.
            goal: Destination ``(x, y)`` position.

        Returns:
            Ordered waypoints excluding ``start`` and ending at ``goal``.
        """
        start_pt = (int(start[0]), int(start[1]))
        goal_pt = (int(goal[0]), int(goal[1]))
        if start_pt == goal_pt:
            return []

        # Special case: directly above/below or beside the target -> straight line.
        if self.is_special_case(start_pt, goal_pt):
            return [goal_pt]

        waypoints: List[Point] = []
        cur = start_pt

        # Step 1: reach a street with a single-axis move (shortest correction).
        if not is_street_point(cur[0], cur[1]):
            street_y = nearest_street_line(cur[1])
            street_x = nearest_street_line(cur[0])
            if abs(street_y - cur[1]) <= abs(street_x - cur[0]):
                nxt = (cur[0], street_y)
            else:
                nxt = (street_x, cur[1])
            waypoints.append(nxt)
            cur = nxt

        # Step 2: travel along the street onto the 50-unit lattice.
        start_node = (snap_to_lattice(cur[0]), snap_to_lattice(cur[1]))
        if start_node[0] != cur[0] or start_node[1] != cur[1]:
            mid = (start_node[0], cur[1])
            if mid != cur:
                waypoints.append(mid)
                cur = mid
            if start_node != cur:
                waypoints.append(start_node)
                cur = start_node

        # Step 3: street-following search on the lattice.
        goal_node = (snap_to_lattice(goal_pt[0]), snap_to_lattice(goal_pt[1]))
        waypoints.extend(self._search(start_node, goal_node))

        # Step 4: final approach to a non-lattice goal (not expected for grid centers).
        if goal_pt != goal_node and (not waypoints or waypoints[-1] != goal_pt):
            waypoints.append(goal_pt)
        return waypoints

    def plan_route(self, start: Sequence[int], stops: Sequence[Sequence[int]]) -> List[Point]:
        """Plan a continuous route visiting ``stops`` in order.

        Args:
            start: Starting position.
            stops: Ordered destinations (e.g. restaurant then customer).

        Returns:
            Concatenated waypoints for all legs.
        """
        points: List[Point] = []
        cur = (int(start[0]), int(start[1]))
        for stop in stops:
            stop_pt = (int(stop[0]), int(stop[1]))
            points.extend(self.plan(cur, stop_pt))
            cur = stop_pt
        return points

    @staticmethod
    def route_length(start: Sequence[int], points: Sequence[Point]) -> float:
        """Return the Euclidean length of the polyline ``start -> points``."""
        total = 0.0
        cx, cy = start[0], start[1]
        for px, py in points:
            total += ((px - cx) ** 2 + (py - cy) ** 2) ** 0.5
            cx, cy = px, py
        return total

    def _search(self, start: Point, goal: Point) -> List[Point]:
        """Breadth-first search on the lattice over street points.

        Returns:
            Lattice points from (excluding) start to (including) goal.
        """
        if start == goal:
            return []
        prev = {start: None}
        queue = deque([start])
        while queue:
            node = queue.popleft()
            if node == goal:
                break
            for dx, dy in _DIRECTIONS:
                nxt = (node[0] + dx, node[1] + dy)
                if not (0 <= nxt[0] <= MAP_SIZE and 0 <= nxt[1] <= MAP_SIZE):
                    continue
                if nxt in prev:
                    continue
                if not (is_street_point(nxt[0], nxt[1]) or nxt == goal):
                    continue
                prev[nxt] = node
                queue.append(nxt)

        if goal not in prev:
            logger.warning("No street path from %s to %s; using direct fallback", start, goal)
            return [goal]

        path: List[Point] = []
        node = goal
        while node != start:
            path.append(node)
            node = prev[node]
        path.reverse()
        return path
