"""Grid-based path planning for the food delivery simulator.

The city is an 8x8 grid of 100x100 unit cells on an 800x800 coordinate plane.
Streets are the grid lines (points whose x or y coordinate is a multiple of
100).  Restaurant and customer locations are the centres of cells, i.e. points
whose coordinates are both ``50 mod 100``.

Movement is modelled on a lattice with a step of 50 units.  Every lattice
point that lies on a street, or is a cell centre, is a valid node.  Edges
follow streets, and a cell centre may only be entered from or left to one of
the four surrounding street points.  Breadth-first search therefore always
returns a shortest path that prefers streets.
"""

import logging
from collections import deque
from typing import Dict, List, Optional, Tuple

Point = Tuple[int, int]

logger = logging.getLogger(__name__)

GRID_SIZE = 8
CELL_SIZE = 100
MAP_SIZE = GRID_SIZE * CELL_SIZE          # 800 units
CELL_CENTER_OFFSET = CELL_SIZE // 2       # 50 units
STEP = 50                                 # lattice resolution in units
_DIRECTIONS = ((STEP, 0), (-STEP, 0), (0, STEP), (0, -STEP))


def clamp_coordinate(value: int) -> int:
    """Clamp a coordinate into the map range ``[0, MAP_SIZE]``.

    Args:
        value: Raw coordinate value.

    Returns:
        The clamped integer coordinate.
    """
    return max(0, min(MAP_SIZE, int(value)))


def to_grid_index(value: int) -> int:
    """Return the cell index (0-7) that contains a coordinate.

    Args:
        value: Coordinate value in units.

    Returns:
        Cell index along one axis.
    """
    index = clamp_coordinate(value) // CELL_SIZE
    return min(index, GRID_SIZE - 1)


def to_grid_center(value: int) -> int:
    """Convert a coordinate to the centre of its grid cell.

    Implements ``center = (grid // 100) * 100 + 50``.

    Args:
        value: Coordinate value in units.

    Returns:
        Centre coordinate of the containing cell.
    """
    return to_grid_index(value) * CELL_SIZE + CELL_CENTER_OFFSET


def snap_to_cell_center(x: int, y: int) -> Point:
    """Snap an (x, y) pair to the centre of the containing grid cell.

    Args:
        x: Input x coordinate.
        y: Input y coordinate.

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    return (to_grid_center(x), to_grid_center(y))


def snap_to_lattice(value: int) -> int:
    """Round a coordinate to the nearest multiple of the lattice step.

    Args:
        value: Coordinate value.

    Returns:
        Nearest multiple of ``STEP`` inside the map.
    """
    snapped = ((int(value) + STEP // 2) // STEP) * STEP
    return max(0, min(MAP_SIZE, snapped))


def is_cell_center(point: Point) -> bool:
    """Return True if ``point`` is the centre of a grid cell."""
    x, y = point
    return (x % CELL_SIZE == CELL_CENTER_OFFSET
            and y % CELL_SIZE == CELL_CENTER_OFFSET)


def is_street(point: Point) -> bool:
    """Return True if ``point`` lies on a street (a grid line)."""
    x, y = point
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def is_in_map(point: Point) -> bool:
    """Return True if ``point`` lies inside the 800x800 map."""
    x, y = point
    return 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def build_grid() -> List[List[str]]:
    """Create the 8x8 grid map used for system-level bookkeeping.

    Returns:
        A list of 8 rows of 8 cell symbols, all initialised to ``"."``.
    """
    return [["." for _ in range(GRID_SIZE)] for _ in range(GRID_SIZE)]


def _edge_allowed(a: Point, b: Point) -> bool:
    """Decide whether a unit lattice edge between ``a`` and ``b`` is usable.

    Rules:
        * A cell centre connects only to street points next to it.
        * Two street points connect only if the segment lies on a street,
          i.e. horizontal segments need ``y % 100 == 0`` and vertical
          segments need ``x % 100 == 0``.
    """
    a_center = is_cell_center(a)
    b_center = is_cell_center(b)
    if a_center and b_center:
        return False
    if a_center or b_center:
        other = b if a_center else a
        return is_street(other)
    if not (is_street(a) and is_street(b)):
        return False
    if a[1] == b[1]:
        return a[1] % CELL_SIZE == 0
    return a[0] % CELL_SIZE == 0


class PathPlanner:
    """Breadth-first, street-following path planner on the 50-unit lattice."""

    @staticmethod
    def neighbors(point: Point) -> List[Point]:
        """Return the lattice neighbours of ``point`` reachable along streets.

        Args:
            point: A lattice point.

        Returns:
            List of adjacent points connected by a valid edge.
        """
        x, y = point
        result: List[Point] = []
        for dx, dy in _DIRECTIONS:
            candidate = (x + dx, y + dy)
            if is_in_map(candidate) and _edge_allowed(point, candidate):
                result.append(candidate)
        return result

    def find_path(self, start: Point, goal: Point) -> List[Point]:
        """Find the shortest street-following path from ``start`` to ``goal``.

        Args:
            start: Starting point (snapped to the lattice if necessary).
            goal: Destination point (snapped to the lattice if necessary).

        Returns:
            List of points from start to goal inclusive, or an empty list if
            the goal cannot be reached.
        """
        start = (snap_to_lattice(start[0]), snap_to_lattice(start[1]))
        goal = (snap_to_lattice(goal[0]), snap_to_lattice(goal[1]))
        if start == goal:
            return [start]

        queue = deque([start])
        parent: Dict[Point, Optional[Point]] = {start: None}
        while queue:
            current = queue.popleft()
            if current == goal:
                break
            for nxt in self.neighbors(current):
                if nxt not in parent:
                    parent[nxt] = current
                    queue.append(nxt)

        if goal not in parent:
            logger.debug("No path from %s to %s", start, goal)
            return []

        path: List[Point] = []
        node: Optional[Point] = goal
        while node is not None:
            path.append(node)
            node = parent[node]
        path.reverse()
        return path

    def path_length(self, start: Point, goal: Point) -> Optional[int]:
        """Return the travel distance in units along the planned path.

        Args:
            start: Starting point.
            goal: Destination point.

        Returns:
            Distance in units, or None if the goal is unreachable.
        """
        path = self.find_path(start, goal)
        if not path:
            return None
        return (len(path) - 1) * STEP

    @staticmethod
    def is_aligned(a: Point, b: Point) -> bool:
        """Return True if two points share an x or y coordinate.

        This covers the special case where one point is directly above or
        below (or left or right of) the other.
        """
        return a[0] == b[0] or a[1] == b[1]
