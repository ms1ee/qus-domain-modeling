"""Grid-based path planning for riders.

Riders move one unit at a time. When ``prefer_streets`` is enabled, movement
follows the street grid: horizontal moves happen only on horizontal streets
(y is a multiple of 100) and vertical moves only on vertical streets
(x is a multiple of 100). At each intersection the rider turns toward the
target, which produces right-angle turns and straight-line movement.
"""

import logging
from typing import List, Sequence, Tuple

from grid import CELL_SIZE, MAP_SIZE

logger = logging.getLogger(__name__)


def _sign(value: int) -> int:
    """Return -1, 0 or 1 according to the sign of ``value``."""
    if value > 0:
        return 1
    if value < 0:
        return -1
    return 0


def _street_step(x: int, y: int, target_x: int, target_y: int) -> Tuple[int, int]:
    """Return the next unit step along the street network.

    Rules, applied in order:
        1. Off-road point: move vertically toward the nearest street.
        2. On a horizontal street and not aligned with the target column:
           move horizontally.
        3. On a vertical street and not aligned with the target row:
           move vertically.
        4. Fallback: move horizontally if the column differs, else vertically.
    """
    if x % CELL_SIZE != 0 and y % CELL_SIZE != 0:
        nearest_y = min(MAP_SIZE, max(0, int(round(y / CELL_SIZE)) * CELL_SIZE))
        return (x, y + _sign(nearest_y - y))
    if y % CELL_SIZE == 0 and x != target_x:
        return (x + _sign(target_x - x), y)
    if x % CELL_SIZE == 0 and y != target_y:
        return (x, y + _sign(target_y - y))
    if x != target_x:
        return (x + _sign(target_x - x), y)
    return (x, y + _sign(target_y - y))


class PathPlanner:
    """Computes the next step and full routes between map points.

    Attributes:
        prefer_streets: When True, movement follows the street grid.
    """

    MAX_STEPS = 10000

    def __init__(self, prefer_streets: bool = True) -> None:
        """Create a planner.

        Args:
            prefer_streets: Whether to restrict movement to streets.
        """
        self.prefer_streets = prefer_streets

    def next_step(self, x: int, y: int, target_x: int, target_y: int) -> Tuple[int, int]:
        """Return the position after one unit of movement toward the target.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            target_x: Target x coordinate.
            target_y: Target y coordinate.

        Returns:
            The new (x, y) position. Equal to the input when already arrived.
        """
        if x == target_x and y == target_y:
            return (x, y)
        if not self.prefer_streets:
            if x != target_x:
                return (x + _sign(target_x - x), y)
            return (x, y + _sign(target_y - y))
        return _street_step(x, y, target_x, target_y)

    def build_path(
        self, start: Tuple[int, int], waypoints: Sequence[Tuple[int, int]]
    ) -> List[Tuple[int, int]]:
        """Build the unit-step path from a start point through waypoints.

        Args:
            start: Starting (x, y) position.
            waypoints: Ordered destinations, e.g. [restaurant, customer].

        Returns:
            Every visited point after the start, in order.

        Raises:
            RuntimeError: If the path exceeds MAX_STEPS for one leg.
        """
        points: List[Tuple[int, int]] = []
        x, y = start
        for target_x, target_y in waypoints:
            steps = 0
            while (x, y) != (target_x, target_y):
                x, y = self.next_step(x, y, target_x, target_y)
                points.append((x, y))
                steps += 1
                if steps > self.MAX_STEPS:
                    logger.error("Path planning exceeded step limit.")
                    raise RuntimeError("Path planning exceeded step limit")
        return points

    def path_length(
        self, start: Tuple[int, int], waypoints: Sequence[Tuple[int, int]]
    ) -> int:
        """Return the number of unit steps of the planned route."""
        return len(self.build_path(start, waypoints))
