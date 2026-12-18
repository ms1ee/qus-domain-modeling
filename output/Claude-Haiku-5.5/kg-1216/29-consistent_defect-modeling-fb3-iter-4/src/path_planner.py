"""Grid map definition and grid-based path planning.

The map is an 800x800 coordinate system split into an 8x8 grid of 100x100
cells. Lines whose x or y coordinate is a multiple of 100 are streets. Restaurant
and customer locations are placed at the top-left corner of their cell, which
always lies on a street intersection. Riders move along streets, making
right-angle turns when necessary.
"""

from typing import List, Optional, Tuple

MAP_SIZE = 800
CELL_SIZE = 100


class GridMap:
    """Represents the 8x8 grid map of the city.

    Attributes:
        map_size: Width and height of the coordinate system (800).
        cell_size: Side length of one grid cell (100).
        grid_dimension: Number of cells per row/column (8).
    """

    def __init__(self, map_size: int = MAP_SIZE, cell_size: int = CELL_SIZE) -> None:
        """Create a grid map.

        Args:
            map_size: Side length of the map in units.
            cell_size: Side length of one cell in units.

        Raises:
            ValueError: If the sizes are not positive or do not divide evenly.
        """
        if map_size <= 0 or cell_size <= 0 or map_size % cell_size != 0:
            raise ValueError("map_size must be a positive multiple of cell_size")
        self.map_size = map_size
        self.cell_size = cell_size
        self.grid_dimension = map_size // cell_size

    def is_valid_coordinate(self, x: int, y: int) -> bool:
        """Return True if (x, y) lies within the map bounds."""
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def snap_to_cell(self, x: int, y: int) -> Tuple[int, int]:
        """Convert a coordinate to the top-left corner of its grid cell.

        Coordinates at or beyond the far edge are clamped into the last cell,
        so 800 maps to 700.

        Args:
            x: Input x coordinate.
            y: Input y coordinate.

        Returns:
            Tuple (cell_x, cell_y) of integer top-left corner coordinates.
        """
        last = self.grid_dimension - 1
        col = min(max(int(x) // self.cell_size, 0), last)
        row = min(max(int(y) // self.cell_size, 0), last)
        return col * self.cell_size, row * self.cell_size

    def cell_center(self, grid_x: int, grid_y: int) -> Tuple[int, int]:
        """Return the centre point of the cell containing (grid_x, grid_y).

        Uses ``center = (grid // cell_size) * cell_size + cell_size // 2``.
        """
        half = self.cell_size // 2
        return (grid_x // self.cell_size) * self.cell_size + half, \
            (grid_y // self.cell_size) * self.cell_size + half

    def is_street(self, x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line)."""
        return x % self.cell_size == 0 or y % self.cell_size == 0


class PathPlanner:
    """Computes street-following movement steps and routes.

    Movement priority:
        1. Along the horizontal street if the rider is on one.
        2. Along the vertical street if the rider is on one.
        3. Otherwise straight toward the target along the remaining axis.

    Riders never block each other, so no circular waiting (deadlock) can occur.
    """

    def __init__(self, grid_map: Optional[GridMap] = None) -> None:
        """Create a planner bound to a grid map.

        Args:
            grid_map: Map to plan on; a default 8x8 map is created if omitted.
        """
        self.grid_map = grid_map if grid_map is not None else GridMap()
        self.grid_dimension = self.grid_map.grid_dimension
        self.cell_size = self.grid_map.cell_size

    def next_step(self, x: int, y: int, target_x: int, target_y: int,
                  budget: int) -> Tuple[int, int, int]:
        """Advance from (x, y) toward the target by at most ``budget`` units.

        The movement is always axis-aligned. The step never overshoots the
        target on the chosen axis.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            target_x: Target x coordinate.
            target_y: Target y coordinate.
            budget: Maximum units that may be travelled this step.

        Returns:
            Tuple (new_x, new_y, used) where ``used`` is the distance covered.
        """
        dx = target_x - x
        dy = target_y - y
        if budget <= 0 or (dx == 0 and dy == 0):
            return x, y, 0

        on_horizontal_street = y % self.cell_size == 0
        on_vertical_street = x % self.cell_size == 0

        if dx != 0 and on_horizontal_street:
            move_x = True
        elif dy != 0 and on_vertical_street:
            move_x = False
        else:
            move_x = dx != 0

        if move_x:
            step = min(budget, abs(dx))
            return x + (step if dx > 0 else -step), y, step
        step = min(budget, abs(dy))
        return x, y + (step if dy > 0 else -step), step

    def route_length(self, ax: int, ay: int, bx: int, by: int) -> int:
        """Return the street (Manhattan) distance between two points."""
        return abs(bx - ax) + abs(by - ay)

    def is_directly_aligned(self, x: int, y: int, target_x: int, target_y: int) -> bool:
        """Return True if the point shares a street row or column with the target."""
        return x == target_x or y == target_y

    def simulate_route(self, start_x: int, start_y: int,
                       stops: List[Tuple[int, int]],
                       speed: int) -> Tuple[List[Tuple[int, int]], int]:
        """Pre-compute the route through ``stops`` and the number of ticks needed.

        The simulation mirrors ``Rider.move``: arriving at a stop ends the tick.

        Args:
            start_x: Starting x coordinate.
            start_y: Starting y coordinate.
            stops: Ordered destinations (restaurant, then customer).
            speed: Units travelled per tick.

        Returns:
            Tuple (points, ticks) where ``points`` contains every visited
            position including the start, and ``ticks`` is the estimated time.
        """
        points: List[Tuple[int, int]] = [(start_x, start_y)]
        x, y = start_x, start_y
        ticks = 0
        for tx, ty in stops:
            while (x, y) != (tx, ty):
                ticks += 1
                budget = speed
                while budget > 0 and (x, y) != (tx, ty):
                    nx, ny, used = self.next_step(x, y, tx, ty, budget)
                    if used == 0:
                        break
                    x, y = nx, ny
                    budget -= used
                    points.append((x, y))
        return points, ticks
