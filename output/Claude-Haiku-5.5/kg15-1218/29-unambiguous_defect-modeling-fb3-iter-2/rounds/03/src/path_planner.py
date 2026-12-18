"""Grid map definition and street-first path planning.

The city is an 800x800 unit square divided into an 8x8 grid of 100x100
cells. Streets run along every grid line, i.e. a point is on a road when its
x or y coordinate is a multiple of 100. Integer-hundred points (both
coordinates multiples of 100) are intersections and location points where
restaurants, customers and route stops live. Other road points lie mid-block
between two intersections. Adjacent intersections are one "block" (100
units) apart.
"""

import logging
import math
from dataclasses import dataclass, field
from typing import Iterable, List, Optional, Sequence, Set, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = 8
BLOCK_LENGTH = CELL_SIZE

logger = logging.getLogger(__name__)


def is_valid_coordinate(value: object) -> bool:
    """Return True if ``value`` is an integer (not bool) inside 0..MAP_SIZE."""
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and 0 <= value <= MAP_SIZE
    )


def snap_coordinate(value: int) -> int:
    """Snap a raw coordinate to the nearest multiple of CELL_SIZE in range.

    Args:
        value: Raw coordinate in the range 0..MAP_SIZE.

    Returns:
        The nearest street-grid coordinate (0, 100, ..., 800).
    """
    snapped = ((int(value) + CELL_SIZE // 2) // CELL_SIZE) * CELL_SIZE
    return max(0, min(MAP_SIZE, snapped))


def snap_point(point: Sequence[int]) -> Point:
    """Snap an ``(x, y)`` pair to the nearest street intersection."""
    x, y = point
    return snap_coordinate(x), snap_coordinate(y)


def is_road(x: int, y: int) -> bool:
    """Return True if the point lies on a street (x or y on a grid line)."""
    if not (0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE):
        return False
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def is_intersection(x: int, y: int) -> bool:
    """Return True if both coordinates lie on grid lines."""
    return (
        0 <= x <= MAP_SIZE
        and 0 <= y <= MAP_SIZE
        and x % CELL_SIZE == 0
        and y % CELL_SIZE == 0
    )


def manhattan(a: Point, b: Point) -> int:
    """Return the street (Manhattan) distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def grid_cell_center(x: int, y: int) -> Point:
    """Return the centre point of the grid cell containing ``(x, y)``.

    Implements ``center_x = (grid_x // 100) * 100 + 50``; indices are clamped
    so that the map edge (800) belongs to the last cell.
    """
    col = min(x // CELL_SIZE, GRID_DIM - 1)
    row = min(y // CELL_SIZE, GRID_DIM - 1)
    return col * CELL_SIZE + CELL_SIZE // 2, row * CELL_SIZE + CELL_SIZE // 2


@dataclass
class GridCell:
    """One 100x100 cell of the map.

    Attributes:
        row: Row index (0 = bottom).
        col: Column index (0 = left).
        is_road: True if the cell is bordered by streets.
        is_location: True if an order location lies in this cell.
    """

    row: int
    col: int
    is_road: bool = True
    is_location: bool = False


class GridMap:
    """The 8x8 grid of cells that makes up the city map."""

    def __init__(self, width: int = GRID_DIM, height: int = GRID_DIM,
                 cell_size: int = CELL_SIZE) -> None:
        self.width = width
        self.height = height
        self.cell_size = cell_size
        self.cells: List[GridCell] = [
            GridCell(row=r, col=c)
            for r in range(height)
            for c in range(width)
        ]

    def cell_at(self, x: int, y: int) -> GridCell:
        """Return the cell containing point ``(x, y)``."""
        col = min(max(x // self.cell_size, 0), self.width - 1)
        row = min(max(y // self.cell_size, 0), self.height - 1)
        return self.cells[row * self.width + col]

    def mark_location(self, x: int, y: int) -> None:
        """Flag the cell containing ``(x, y)`` as holding an order location."""
        self.cell_at(x, y).is_location = True


@dataclass
class Route:
    """A planned route.

    Attributes:
        path: Points to visit in order (excluding the start point).
        total_distance: Total street distance in units.
        estimated_ticks: Estimated number of ticks to complete the route.
    """

    path: List[Point] = field(default_factory=list)
    total_distance: float = 0.0
    estimated_ticks: int = 0


def _straight_segment(a: Point, b: Point) -> List[Point]:
    """Return the intersections from ``a`` (exclusive) to ``b`` (inclusive).

    Only axis-aligned segments are supported.

    Raises:
        ValueError: If the two points are not on the same row or column.
    """
    ax, ay = a
    bx, by = b
    if ax == bx and ay == by:
        return []
    if ax == bx:
        step = BLOCK_LENGTH if by > ay else -BLOCK_LENGTH
        return [(ax, y) for y in range(ay + step, by + step, step)]
    if ay == by:
        step = BLOCK_LENGTH if bx > ax else -BLOCK_LENGTH
        return [(x, ay) for x in range(ax + step, bx + step, step)]
    raise ValueError("segment must be axis-aligned")


def _entry_point(point: Point, goal: Point) -> Point:
    """Return the intersection a rider must reach first when leaving ``point``.

    Intersections return themselves. A mid-block road point returns whichever
    of its two bounding intersections on the same street is closer to ``goal``.

    Raises:
        ValueError: If the point is not on a road.
    """
    x, y = point
    if is_intersection(x, y):
        return point
    if y % CELL_SIZE == 0:
        candidates = [(x // CELL_SIZE * CELL_SIZE, y),
                      ((x // CELL_SIZE + 1) * CELL_SIZE, y)]
    elif x % CELL_SIZE == 0:
        candidates = [(x, y // CELL_SIZE * CELL_SIZE),
                      (x, (y // CELL_SIZE + 1) * CELL_SIZE)]
    else:
        raise ValueError(f"{point} is not on a road")
    candidates = [c for c in candidates if 0 <= c[0] <= MAP_SIZE and 0 <= c[1] <= MAP_SIZE]
    return min(candidates, key=lambda c: manhattan(c, goal))


class PathPlanner:
    """Street-first pathfinding on the grid.

    Routes are built from straight street segments joined by at most one
    right-angle turn. When the start and goal share a row or column (the
    rider is directly above/below/beside the target) the rider simply drives
    straight along that street (special-case handling). A rider starting
    mid-block first drives to the nearer intersection on its street.
    """

    algorithm = "street-first L-shaped routing"

    def __init__(self, grid: Optional[GridMap] = None) -> None:
        self.grid = grid if grid is not None else GridMap()

    def plan(self, start: Point, goal: Point,
             avoid: Optional[Iterable[Point]] = None) -> List[Point]:
        """Compute the points from ``start`` to ``goal``.

        Args:
            start: Current road point (intersection or mid-block).
            goal: Destination intersection.
            avoid: Optional intersections to keep off when an alternative
                one-turn route exists (used for conflict avoidance).

        Returns:
            Points to visit, excluding ``start`` and including ``goal``.
            Empty if already at the goal.

        Raises:
            ValueError: If the start is not on a road or the goal is not an
                intersection.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if not is_road(start[0], start[1]):
            raise ValueError(f"{start} is not on a road")
        if not is_intersection(goal[0], goal[1]):
            raise ValueError(f"{goal} is not a street intersection")
        if start == goal:
            return []
        entry = _entry_point(start, goal)
        prefix = [] if entry == start else [entry]
        if entry == goal:
            return prefix
        return prefix + self._plan_intersections(entry, goal, avoid)

    def _plan_intersections(self, start: Point, goal: Point,
                            avoid: Optional[Iterable[Point]]) -> List[Point]:
        """Plan between two intersections using straight segments."""
        if start[0] == goal[0] or start[1] == goal[1]:
            return _straight_segment(start, goal)

        horizontal_corner = (goal[0], start[1])
        vertical_corner = (start[0], goal[1])
        avoid_set: Set[Point] = set(avoid or ())
        if horizontal_corner in avoid_set and vertical_corner not in avoid_set:
            corner = vertical_corner
        else:
            corner = horizontal_corner
        return _straight_segment(start, corner) + _straight_segment(corner, goal)

    def plan_route(self, start: Point, restaurant: Point, customer: Point,
                   speed: int) -> Route:
        """Plan the continuous route start -> restaurant -> customer.

        Args:
            start: Rider's current position.
            restaurant: Pickup intersection.
            customer: Delivery intersection.
            speed: Rider speed in units per tick.

        Returns:
            A Route describing the full trip.
        """
        to_restaurant = self.plan(start, restaurant)
        to_customer = self.plan(restaurant, customer)
        distance = float(manhattan(start, restaurant) + manhattan(restaurant, customer))
        return Route(
            path=to_restaurant + to_customer,
            total_distance=distance,
            estimated_ticks=self.estimate_ticks(distance, speed),
        )

    @staticmethod
    def estimate_ticks(distance: float, speed: int) -> int:
        """Estimate ticks needed to travel ``distance`` at ``speed`` units/tick."""
        if speed <= 0:
            raise ValueError("speed must be positive")
        return int(math.ceil(distance / speed))
