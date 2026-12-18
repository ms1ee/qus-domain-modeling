"""Grid-based path planning for the food delivery simulator.

The city is an 800x800 unit square divided into an 8x8 grid of 100x100
cells. Every grid line is a street, so the road network consists of all
points whose x or y coordinate is a multiple of 100. Restaurants and
customers are located on intersections (multiples of 100 on both axes).
Routes always follow streets and contain at most one right-angle turn.
"""

from typing import List, Tuple

Point = Tuple[int, int]

GRID_SIZE = 8
CELL_SIZE = 100
MAP_SIZE = GRID_SIZE * CELL_SIZE


class Cell:
    """A single cell of the 8x8 city grid."""

    def __init__(self, grid_x: int, grid_y: int,
                 is_street: bool = False, symbol: str = ".") -> None:
        """Create a grid cell.

        Args:
            grid_x: Column index of the cell (0-based).
            grid_y: Row index of the cell (0-based).
            is_street: Whether the cell is a street cell.
            symbol: Character used to render the cell.
        """
        self.grid_x = grid_x
        self.grid_y = grid_y
        self.is_street = is_street
        self.symbol = symbol


class GridMap:
    """Collection of grid cells describing the city layout."""

    def __init__(self, width: int = GRID_SIZE, height: int = GRID_SIZE,
                 cell_size: int = CELL_SIZE) -> None:
        """Build the grid and its cells.

        Args:
            width: Number of cell columns.
            height: Number of cell rows.
            cell_size: Edge length of one cell in map units.
        """
        self.width = width
        self.height = height
        self.cell_size = cell_size
        self.cells: List[Cell] = [
            Cell(gx, gy) for gy in range(height) for gx in range(width)
        ]

    def get_cell(self, grid_x: int, grid_y: int) -> Cell:
        """Return the cell at the given grid indices.

        Args:
            grid_x: Column index.
            grid_y: Row index.

        Returns:
            The matching Cell.

        Raises:
            IndexError: If the indices are outside the grid.
        """
        if not (0 <= grid_x < self.width and 0 <= grid_y < self.height):
            raise IndexError(f"Cell ({grid_x}, {grid_y}) is outside the grid")
        return self.cells[grid_y * self.width + grid_x]


class PathPlanner:
    """Computes street-following routes on the grid map."""

    def __init__(self, grid_size: int = GRID_SIZE,
                 cell_size: int = CELL_SIZE) -> None:
        """Create a planner for a ``grid_size`` x ``grid_size`` city.

        Args:
            grid_size: Number of cells along each axis.
            cell_size: Edge length of one cell in map units.
        """
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.map_size = grid_size * cell_size
        self.grid = GridMap(grid_size, grid_size, cell_size)

    def clamp(self, value: int) -> int:
        """Clamp a coordinate into the valid map range ``[0, map_size]``."""
        return max(0, min(self.map_size, int(value)))

    def snap_to_intersection(self, x: int, y: int) -> Point:
        """Snap an arbitrary coordinate to the nearest street intersection.

        Coordinates are rounded to the nearest multiple of ``cell_size``
        and clamped to the map boundaries.

        Args:
            x: Input x coordinate.
            y: Input y coordinate.

        Returns:
            The adjusted (x, y) intersection.
        """
        half = self.cell_size // 2

        def snap(value: int) -> int:
            return self.clamp(((int(value) + half) // self.cell_size) * self.cell_size)

        return snap(x), snap(y)

    def cell_center(self, x: int, y: int) -> Point:
        """Return the center point of the grid cell containing (x, y).

        Uses ``center_x = (grid_x // 100) * 100 + 50``, with grid indices
        clamped to the grid bounds.

        Args:
            x: x coordinate.
            y: y coordinate.

        Returns:
            The (x, y) center of the containing cell.
        """
        half = self.cell_size // 2

        def center(value: int) -> int:
            index = min(max(int(value) // self.cell_size, 0), self.grid_size - 1)
            return index * self.cell_size + half

        return center(x), center(y)

    def is_street(self, x: int, y: int) -> bool:
        """Return True if (x, y) lies on the road network."""
        if not (0 <= x <= self.map_size and 0 <= y <= self.map_size):
            return False
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_intersection(self, x: int, y: int) -> bool:
        """Return True if (x, y) is a street intersection (restaurant/customer site)."""
        return (0 <= x <= self.map_size and 0 <= y <= self.map_size
                and x % self.cell_size == 0 and y % self.cell_size == 0)

    def intersections(self) -> List[Point]:
        """Return every intersection point of the grid (9x9 = 81 points)."""
        steps = range(self.grid_size + 1)
        return [(i * self.cell_size, j * self.cell_size) for j in steps for i in steps]

    @staticmethod
    def distance(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points.

        On the street network this equals the length of the shortest route.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def _segment(a: Point, b: Point) -> List[Point]:
        """Return unit steps from ``a`` to ``b`` (exclusive of ``a``, inclusive of ``b``).

        Raises:
            ValueError: If the segment is neither horizontal nor vertical.
        """
        ax, ay = a
        bx, by = b
        if ax == bx:
            step = 1 if by > ay else -1
            return [(ax, y) for y in range(ay + step, by + step, step)]
        if ay == by:
            step = 1 if bx > ax else -1
            return [(x, ay) for x in range(ax + step, bx + step, step)]
        raise ValueError(f"Segment {a} -> {b} is not axis-aligned")

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Compute a street-following route from ``start`` to ``goal``.

        Inputs are normalised first: an off-road start is snapped to the
        nearest intersection, and a non-intersection goal is snapped to the
        nearest intersection. This keeps routing robust for orders created
        directly with arbitrary coordinates.

        Movement is axis-aligned with at most one right-angle turn. When the
        start lies on a vertical street the rider moves vertically first;
        otherwise it moves horizontally first.

        Args:
            start: Current position.
            goal: Destination.

        Returns:
            Ordered unit-step points from the start (excluded) to the goal
            (included). The list is empty if start equals goal.
        """
        sx, sy = int(start[0]), int(start[1])
        gx, gy = int(goal[0]), int(goal[1])
        if not self.is_street(sx, sy):
            sx, sy = self.snap_to_intersection(sx, sy)
        if not self.is_intersection(gx, gy):
            gx, gy = self.snap_to_intersection(gx, gy)
        start = (sx, sy)
        goal = (gx, gy)

        if sx % self.cell_size == 0:
            corner = (sx, gy)
        else:
            corner = (gx, sy)
        return self._segment(start, corner) + self._segment(corner, goal)


DEFAULT_PLANNER = PathPlanner()
