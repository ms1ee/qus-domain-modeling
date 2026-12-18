"""Grid map, location model and grid-based path planning.

The map is an 800x800 coordinate system split into an 8x8 grid of 100x100
cells. Restaurant and customer points are snapped to the centre of their
cell. Streets are grid lines, i.e. points whose x or y coordinate is a
multiple of the cell size.
"""

import logging
from typing import Iterable, List, Optional, Sequence, Set, Tuple

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
MAX_ROUTE_STEPS = 10000

Point = Tuple[int, int]


def validate_coordinate(value: object, name: str = "coordinate") -> int:
    """Validate that a value is an integer within the map range.

    Args:
        value: Value to validate.
        name: Human readable name used in error messages.

    Returns:
        The validated integer.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(
            f"{name} must be between 0 and {MAP_SIZE}, got {value}"
        )
    return value


def sign(value: int) -> int:
    """Return -1, 0 or 1 depending on the sign of ``value``."""
    return (value > 0) - (value < 0)


def manhattan_distance(a: Point, b: Point) -> int:
    """Return the grid (Manhattan) distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def to_cell_center(
    x: int, y: int, cell_size: int = CELL_SIZE, map_size: int = MAP_SIZE
) -> Point:
    """Convert a coordinate to the centre of its grid cell.

    Uses ``center = (value // cell_size) * cell_size + cell_size // 2``.
    Boundary values (e.g. 800) are clamped into the last cell.

    Args:
        x: X coordinate.
        y: Y coordinate.
        cell_size: Width/height of one grid cell.
        map_size: Width/height of the whole map.

    Returns:
        The ``(center_x, center_y)`` tuple.
    """
    cells = map_size // cell_size
    col = min(max(int(x) // cell_size, 0), cells - 1)
    row = min(max(int(y) // cell_size, 0), cells - 1)
    half = cell_size // 2
    return col * cell_size + half, row * cell_size + half


class Location:
    """A point on the map, optionally marked as a street."""

    def __init__(
        self,
        x: int,
        y: int,
        is_road: Optional[bool] = None,
        cell_size: int = CELL_SIZE,
    ) -> None:
        """Create a location.

        Args:
            x: X coordinate.
            y: Y coordinate.
            is_road: Explicit road flag. When ``None`` it is derived from
                the grid lines.
            cell_size: Grid cell size used to derive the road flag.
        """
        self.x = int(x)
        self.y = int(y)
        if is_road is None:
            is_road = self.x % cell_size == 0 or self.y % cell_size == 0
        self.is_road = bool(is_road)

    @property
    def position(self) -> Point:
        """Return the ``(x, y)`` tuple of this location."""
        return self.x, self.y

    def __repr__(self) -> str:
        return f"Location(x={self.x}, y={self.y}, is_road={self.is_road})"


class GridMap:
    """8x8 grid representation of the 800x800 map."""

    def __init__(self, map_size: int = MAP_SIZE, cell_size: int = CELL_SIZE):
        """Create the grid map.

        Args:
            map_size: Width/height of the map in units.
            cell_size: Width/height of one cell in units.

        Raises:
            ValueError: If the sizes are not positive or do not divide evenly.
        """
        if map_size <= 0 or cell_size <= 0 or map_size % cell_size:
            raise ValueError("Invalid map or cell size")
        self.map_size = map_size
        self.cell_size = cell_size
        self.width = map_size // cell_size
        self.height = self.width

    def is_valid(self, x: int, y: int) -> bool:
        """Return True if the point lies inside the map."""
        return (
            isinstance(x, int)
            and isinstance(y, int)
            and 0 <= x <= self.map_size
            and 0 <= y <= self.map_size
        )

    def cell_index(self, x: int, y: int) -> Point:
        """Return the ``(column, row)`` cell index of a point."""
        col = min(max(int(x) // self.cell_size, 0), self.width - 1)
        row = min(max(int(y) // self.cell_size, 0), self.height - 1)
        return col, row

    def is_road(self, x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line)."""
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def location(self, x: int, y: int) -> Location:
        """Return a :class:`Location` for the given point."""
        return Location(x, y, self.is_road(x, y), self.cell_size)


class PathPlanner:
    """Grid-based path planner that prefers straight street movement."""

    def __init__(self, grid_map: Optional[GridMap] = None) -> None:
        """Create a planner bound to a grid map.

        Args:
            grid_map: Map to plan on. A default 8x8 map is created if None.
        """
        self.grid_map = grid_map or GridMap()

    @staticmethod
    def is_directly_aligned(x: int, y: int, tx: int, ty: int) -> bool:
        """Return True if the target is directly above or below the point."""
        return x == tx and y != ty

    def next_step(
        self,
        x: int,
        y: int,
        tx: int,
        ty: int,
        occupied: Optional[Iterable[Point]] = None,
    ) -> Point:
        """Compute the next single-unit step toward a target.

        Horizontal movement is preferred; a right-angle turn is used when the
        horizontal cell is blocked. When the target is directly above or
        below, only vertical movement is used (special case). Cells occupied
        by other riders are avoided unless they are the target itself.

        Args:
            x: Current X coordinate.
            y: Current Y coordinate.
            tx: Target X coordinate.
            ty: Target Y coordinate.
            occupied: Points occupied by other riders.

        Returns:
            The next ``(x, y)`` position; the current position if blocked
            or already at the target.
        """
        if (x, y) == (tx, ty):
            return x, y
        blocked = set(occupied) if occupied else set()
        dx, dy = sign(tx - x), sign(ty - y)
        if dx == 0:
            candidates = [(x, y + dy)]
        else:
            candidates = [(x + dx, y)]
            if dy != 0:
                candidates.append((x, y + dy))
        for nx, ny in candidates:
            if not self.grid_map.is_valid(nx, ny):
                continue
            if (nx, ny) == (tx, ty) or (nx, ny) not in blocked:
                return nx, ny
        return x, y

    def plan_route(
        self, start: Point, *destinations: Point
    ) -> List[Point]:
        """Plan a continuous multi-destination route.

        Args:
            start: Starting point, e.g. the rider's position.
            destinations: Ordered destinations, e.g. restaurant then customer.

        Returns:
            List of visited points, beginning with ``start``.
        """
        current = (int(start[0]), int(start[1]))
        route: List[Point] = [current]
        for dest in destinations:
            target = (int(dest[0]), int(dest[1]))
            steps = 0
            while current != target and steps < MAX_ROUTE_STEPS:
                nxt = self.next_step(current[0], current[1],
                                     target[0], target[1])
                if nxt == current:
                    logger.warning("Route planning stalled at %s", current)
                    break
                current = nxt
                route.append(current)
                steps += 1
        return route

    @staticmethod
    def route_length(route: Sequence[Point]) -> int:
        """Return the total Manhattan length of a route."""
        return sum(
            manhattan_distance(route[i], route[i + 1])
            for i in range(len(route) - 1)
        )

    @staticmethod
    def estimate_ticks(distance: int, speed: int) -> int:
        """Return the number of ticks needed to cover a distance."""
        if speed <= 0:
            return 0
        return -(-int(distance) // speed)
