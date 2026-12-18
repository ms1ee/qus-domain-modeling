"""Grid-based path planning for the food delivery simulator.

The city is an 800x800 unit map divided into an 8x8 grid of 100x100 cells.
Each cell is identified by its center point (cell_index * 100 + 50). Streets
run through the cell centers, i.e. points where x % 100 == 50 or
y % 100 == 50. Restaurant and customer locations are cell centers as well.

Riders only move along streets, one unit at a time. A rider keeps moving along
its current street until it reaches an intersection on the way to its target,
where it may turn. This gives right-angle turns and straight-line movement and
prioritises streets.

Deadlock/conflict handling: riders never block one another. Multiple riders may
occupy the same street point, so no rider can wait forever for another.
"""

import logging
import math
from typing import List, Optional, Tuple

logger = logging.getLogger(__name__)

Point = Tuple[int, int]


def _sign(value: int) -> int:
    """Return -1, 0 or 1 according to the sign of value."""
    return (value > 0) - (value < 0)


class PathPlanner:
    """Plans street-based routes on the grid map.

    Attributes:
        grid_size: Number of cells per side (8).
        cell_size: Size of one cell in units (100).
        map_size: Total map size in units (grid_size * cell_size).
        offset: Distance from a cell's top-left corner to its center (50).
    """

    def __init__(self, grid_size: int = 8, cell_size: int = 100) -> None:
        """Create a planner for a square grid.

        Args:
            grid_size: Number of cells along each axis.
            cell_size: Length of one cell in units.
        """
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.map_size = grid_size * cell_size
        self.offset = cell_size // 2

    def clamp(self, value: int) -> int:
        """Clamp a coordinate into the valid map range [0, map_size]."""
        return max(0, min(int(value), self.map_size))

    def snap_to_cell(self, value: int) -> int:
        """Convert a coordinate to the center of its grid cell.

        Uses center_x = (x // 100) * 100 + 50, clamped to the last cell.
        Example: 250 -> 250, 199 -> 150, 800 -> 750.
        """
        clamped = self.clamp(value)
        cell = min(clamped // self.cell_size, self.grid_size - 1)
        return cell * self.cell_size + self.offset

    def is_street(self, x: int, y: int) -> bool:
        """Return True if the point lies on a street (through cell centers)."""
        return x % self.cell_size == self.offset or y % self.cell_size == self.offset

    def is_intersection(self, x: int, y: int) -> bool:
        """Return True if the point is a street intersection (a cell center)."""
        return x % self.cell_size == self.offset and y % self.cell_size == self.offset

    def is_directly_aligned(self, x: int, y: int, tx: int, ty: int) -> bool:
        """Return True when the point is directly above or below the target.

        This is the special case where the rider only has to move vertically.
        """
        return x == tx and y != ty

    def next_unit_step(self, x: int, y: int, tx: int, ty: int) -> Point:
        """Compute the next single-unit move toward a target along streets.

        Rules:
            1. On a horizontal street with x not yet aligned, move horizontally.
            2. On a vertical street with y not yet aligned, move vertically.
            3. Otherwise, if off-road (should not happen), snap to the nearest street.

        Args:
            x, y: Current position.
            tx, ty: Target position.

        Returns:
            The next (x, y) position after one unit of movement.
        """
        if x == tx and y == ty:
            return x, y
        cell = self.cell_size
        on_horizontal = y % cell == self.offset
        on_vertical = x % cell == self.offset
        if on_horizontal and x != tx:
            return x + _sign(tx - x), y
        if on_vertical and y != ty:
            return x, y + _sign(ty - y)
        if not (on_horizontal or on_vertical):
            logger.warning("Off-road position (%d, %d); snapping to street.", x, y)
            return x, self.snap_to_cell(y)
        return x, y

    def advance(self, x: int, y: int, tx: int, ty: int, steps: int) -> Tuple[int, int, int]:
        """Move up to `steps` units toward the target along streets.

        Args:
            x, y: Current position.
            tx, ty: Target position.
            steps: Maximum number of units to move (rider speed).

        Returns:
            Tuple (new_x, new_y, units_moved).
        """
        moved = 0
        for _ in range(max(0, steps)):
            if x == tx and y == ty:
                break
            x, y = self.next_unit_step(x, y, tx, ty)
            moved += 1
        return x, y, moved

    def path_to(self, start: Point, target: Point, max_steps: Optional[int] = None) -> List[Point]:
        """Compute the full unit-step path from start to target.

        Args:
            start: Starting point (x, y).
            target: Destination point (x, y).
            max_steps: Safety limit on path length.

        Returns:
            List of points beginning with start and ending with target
            (or the last reachable point if the guard limit is hit).
        """
        if max_steps is None:
            max_steps = 10 * self.map_size
        points: List[Point] = [start]
        current = start
        for _ in range(max_steps):
            if current == target:
                break
            nxt = self.next_unit_step(current[0], current[1], target[0], target[1])
            if nxt == current:
                logger.warning("Path planning stalled at %s toward %s.", current, target)
                break
            current = nxt
            points.append(current)
        return points

    def plan_route(self, start: Point, restaurant: Point, customer: Point) -> List[Point]:
        """Plan a continuous route: start -> restaurant -> customer.

        The restaurant is visited first, and the route then continues to the
        customer without duplicating the restaurant point.

        Returns:
            List of points for the full route.
        """
        to_restaurant = self.path_to(start, restaurant)
        to_customer = self.path_to(restaurant, customer)
        return to_restaurant + to_customer[1:]

    def estimate_ticks(self, path: List[Point], speed: int) -> int:
        """Estimate the number of ticks needed to traverse a path.

        Args:
            path: Route points (including the start point).
            speed: Rider speed in units per tick.

        Returns:
            Number of ticks, rounded up.
        """
        if speed <= 0:
            return 0
        distance = max(0, len(path) - 1)
        return math.ceil(distance / speed)
