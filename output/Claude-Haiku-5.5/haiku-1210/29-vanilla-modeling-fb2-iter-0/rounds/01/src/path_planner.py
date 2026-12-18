"""Grid-based path planning for riders.

Riders move with an integer speed budget (units per tick). Each tick the
planner spends the whole budget following street-priority rules: a rider
first joins the nearest street, then travels along it, and finally makes the
short approach into the target cell. Special cases (target directly above or
below the rider) are flagged so the rider can report them.
"""

import math
from typing import Tuple

from grid_map import GridMap


class PathPlanner:
    """Computes rider movement on the grid.

    Attributes:
        grid_map: The grid map the planner operates on.
        grid_size: Number of cells per row/column.
        cell_size: Size of one cell in units.
    """

    def __init__(self, grid_map: GridMap = None) -> None:
        """Create a planner for the given grid map.

        Args:
            grid_map: Grid map to plan on; a default 800x800 map is used
                when omitted.
        """
        self.grid_map = grid_map if grid_map is not None else GridMap()
        self.grid_size = self.grid_map.grid_dimension
        self.cell_size = self.grid_map.cell_size

    def nearest_street(self, value: int) -> int:
        """Return the street line (multiple of cell size) nearest to a value.

        Args:
            value: Coordinate along one axis.

        Returns:
            Nearest street coordinate within the map.
        """
        lower = (value // self.cell_size) * self.cell_size
        upper = min(lower + self.cell_size, self.grid_map.map_size)
        return lower if value - lower <= upper - value else upper

    @staticmethod
    def _step(current: int, target: int, speed: int) -> int:
        """Move ``current`` toward ``target`` by at most ``speed`` units.

        Args:
            current: Current coordinate.
            target: Destination coordinate.
            speed: Maximum step size.

        Returns:
            The new coordinate.
        """
        delta = target - current
        if abs(delta) <= speed:
            return target
        return current + speed if delta > 0 else current - speed

    def next_position(
        self, x: int, y: int, target_x: int, target_y: int, speed: int
    ) -> Tuple[int, int, bool]:
        """Compute a single axis-aligned step toward the target.

        Rules, in priority order:
            1. Already at the target: stay.
            2. Target directly above/below (same x): move vertically
               (special case).
            3. Target directly left/right (same y): move horizontally.
            4. Rider off every street: step toward the nearest street.
            5. Rider on a horizontal street: travel along it horizontally,
               then vertically once aligned.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            target_x: Target x coordinate.
            target_y: Target y coordinate.
            speed: Maximum units for this step (must be positive).

        Returns:
            Tuple ``(new_x, new_y, special_case)``.

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        if (x, y) == (target_x, target_y):
            return x, y, False
        if x == target_x:
            return x, self._step(y, target_y, speed), True
        if y == target_y:
            return self._step(x, target_x, speed), y, False
        if y % self.cell_size != 0:
            street_y = self.nearest_street(y)
            return x, self._step(y, street_y, speed), False
        return self._step(x, target_x, speed), y, False

    def advance(
        self, x: int, y: int, target_x: int, target_y: int, speed: int
    ) -> Tuple[int, int, bool, int]:
        """Spend a full tick's movement budget toward the target.

        Repeatedly applies ``next_position`` while budget remains and the
        target has not been reached, so a rider covers up to ``speed``
        units per tick even when it turns corners.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            target_x: Target x coordinate.
            target_y: Target y coordinate.
            speed: Units available this tick (must be positive).

        Returns:
            Tuple ``(new_x, new_y, special_case, distance_moved)``.

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        budget = speed
        special = False
        moved = 0
        while budget > 0 and (x, y) != (target_x, target_y):
            nx, ny, sp = self.next_position(x, y, target_x, target_y, budget)
            step = abs(nx - x) + abs(ny - y)
            if step == 0:
                break
            x, y = nx, ny
            budget -= step
            moved += step
            special = sp
        return x, y, special, moved

    def estimate_ticks(self, distance: int, speed: int) -> int:
        """Estimate the number of ticks needed to cover a distance.

        Args:
            distance: Distance in units.
            speed: Units per tick.

        Returns:
            Ceiling of ``distance / speed``.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        return int(math.ceil(distance / speed))
