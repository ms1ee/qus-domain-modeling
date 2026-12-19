"""Grid map and road-based path planning.

The map is an 800x800 coordinate system divided into 8x8 cells of 100x100
units. Points whose coordinates are both integer hundreds (e.g. 100, 200) are
restaurant/customer locations; every other in-bounds point is a road point.
Riders start on a road (cell centre, e.g. (450, 450)).

Movement rules:
    * Riders move one unit at a time, staying inside the map.
    * When a rider is directly above or below (same column as) the target it
      moves in a straight vertical line (special case).
    * Otherwise it moves horizontally first and then turns onto the target
      column, producing a right-angle route.
    * Routes are deterministic, so two riders never wait on each other in a
      circle; riders may share a point and do not block each other, which
      avoids deadlocks.
"""

import logging
from typing import Iterable, List, Optional, Tuple

Point = Tuple[int, int]

DEFAULT_MAP_SIZE = 800
DEFAULT_CELL_SIZE = 100

logger = logging.getLogger(__name__)


def _sign(value: int) -> int:
    """Return -1, 0 or 1 according to the sign of ``value``."""
    if value > 0:
        return 1
    if value < 0:
        return -1
    return 0


class GridMap:
    """Describes the grid and provides coordinate helpers.

    Attributes:
        map_size: Side length of the square map in units (800).
        cell_size: Side length of one grid cell in units (100).
        grid_size: Number of cells per side (8).
    """

    def __init__(self, map_size: int = DEFAULT_MAP_SIZE,
                 cell_size: int = DEFAULT_CELL_SIZE) -> None:
        """Create a grid map.

        Args:
            map_size: Side length of the map in units.
            cell_size: Side length of one cell in units.

        Raises:
            ValueError: If the map size is not a multiple of the cell size.
        """
        if cell_size <= 0 or map_size % cell_size != 0:
            raise ValueError("map_size must be a positive multiple of cell_size")
        self.map_size = int(map_size)
        self.cell_size = int(cell_size)
        self.grid_size = self.map_size // self.cell_size

    def clamp(self, value: float) -> int:
        """Clamp a coordinate into the map range ``[0, map_size]``.

        Args:
            value: Raw coordinate.

        Returns:
            Integer coordinate inside the map.
        """
        return max(0, min(self.map_size, int(value)))

    def to_cell_origin(self, x: float, y: float) -> Point:
        """Convert a raw coordinate to the top-left corner of its grid cell.

        Example: (250, 730) -> (200, 700).

        Args:
            x: Raw x coordinate.
            y: Raw y coordinate.

        Returns:
            Tuple (x, y) of integer hundreds inside the map.
        """
        cell = self.cell_size
        return (self.clamp(x) // cell) * cell, (self.clamp(y) // cell) * cell

    def in_bounds(self, x: int, y: int) -> bool:
        """Return True if the point lies within the map."""
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_street(self, x: int, y: int) -> bool:
        """Return True if the point is a traversable road point inside the map.

        Every in-bounds point is a road: restaurant/customer points are
        integer-hundred locations and all other points are roads (PRD §2.1).
        """
        return self.in_bounds(x, y)

    def is_intersection(self, x: int, y: int) -> bool:
        """Return True if the point is a restaurant/customer location (integer hundreds)."""
        return x % self.cell_size == 0 and y % self.cell_size == 0 and self.in_bounds(x, y)


class PathPlanner:
    """Grid-based pathfinding that prefers right-angle road movement.

    Attributes:
        grid_map: The GridMap describing the map.
        grid_size: Number of cells per side, copied from the grid map.
    """

    def __init__(self, grid_map: Optional[GridMap] = None) -> None:
        """Create a path planner.

        Args:
            grid_map: Optional grid description; defaults to the 800x800 map.
        """
        self.grid_map = grid_map or GridMap()
        self.grid_size = self.grid_map.grid_size

    def is_special_case(self, x: int, y: int, tx: int, ty: int) -> bool:
        """Return True when the rider is directly above or below the target.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.

        Returns:
            True if the rider shares the target column but not the target point.
        """
        return x == tx and y != ty

    def _candidates(self, x: int, y: int, tx: int, ty: int) -> List[Point]:
        """Return the ordered list of candidate next positions (one unit step)."""
        horizontal = (x + _sign(tx - x), y)
        vertical = (x, y + _sign(ty - y))
        if x == tx:
            # Directly above or below the target: straight vertical movement.
            return [vertical]
        if y == ty:
            # Already on the target row: straight horizontal movement.
            return [horizontal]
        # General case: horizontal along the current road first, then turn.
        return [horizontal, vertical]

    def step_toward(self, x: int, y: int, tx: int, ty: int) -> Point:
        """Compute a single unit step toward the target along roads.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.

        Returns:
            The next (x, y) position. Returns the current position if the
            target is reached or no valid step exists.
        """
        if (x, y) == (tx, ty):
            return x, y
        for nx, ny in self._candidates(x, y, tx, ty):
            if (nx, ny) != (x, y) and self.grid_map.is_street(nx, ny):
                return nx, ny
        logger.debug("No valid step from (%s, %s) toward (%s, %s)", x, y, tx, ty)
        return x, y

    def next_step(self, x: int, y: int, tx: int, ty: int, speed: int) -> Point:
        """Advance up to ``speed`` units toward the target along roads.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            speed: Maximum number of units to move this tick.

        Returns:
            The new (x, y) position after movement (never overshoots the target).
        """
        for _ in range(max(0, int(speed))):
            if (x, y) == (tx, ty):
                break
            x, y = self.step_toward(x, y, tx, ty)
        return x, y

    def build_route(self, start: Point, waypoints: Iterable[Point]) -> List[Point]:
        """Build a continuous road route visiting the waypoints in order.

        Args:
            start: Starting (x, y) position.
            waypoints: Ordered destinations, e.g. [restaurant, customer].

        Returns:
            List of every (x, y) position along the route, beginning with ``start``.
        """
        cx, cy = int(start[0]), int(start[1])
        route: List[Point] = [(cx, cy)]
        for tx, ty in waypoints:
            while (cx, cy) != (tx, ty):
                nx, ny = self.step_toward(cx, cy, tx, ty)
                if (nx, ny) == (cx, cy):
                    break
                route.append((nx, ny))
                cx, cy = nx, ny
        return route
