"""Grid-based path planning for riders moving along the street network.

The map is an 800x800 unit area divided into 8x8 cells of 100x100 units.
Streets are the grid lines (points where x or y is a multiple of 100).
Restaurant and customer locations are cell origins (multiples of 100), so
every route can be expressed as right-angle turns along streets.

Movement rule: a rider first travels horizontally along its current street
(its current y, which is always a street line), then vertically along the
target's x (also a street line). Riders never leave the street network, so
the planner cannot produce off-road positions.

Deadlock/conflict handling: movement is deterministic and one-directional
per leg, and riders are allowed to share streets, so no waiting cycle can
form between riders.
"""

from typing import List, NamedTuple, Sequence, Tuple

CELL_SIZE = 100
GRID_DIMENSION = 8
MAP_SIZE = CELL_SIZE * GRID_DIMENSION

Point = Tuple[int, int]


class StepResult(NamedTuple):
    """Outcome of a single movement step.

    Attributes:
        x: New x coordinate.
        y: New y coordinate.
        moved: Distance travelled during this step (units).
        special_case: True when the target lies directly above or below the
            starting position (same x, different y), so only vertical
            movement is needed.
    """

    x: int
    y: int
    moved: int
    special_case: bool


class PathPlanner:
    """Plans right-angle, street-following routes on the grid map."""

    def __init__(self, grid_size: int = GRID_DIMENSION, cell_size: int = CELL_SIZE) -> None:
        """Create a planner for a square grid.

        Args:
            grid_size: Number of cells per side.
            cell_size: Size of one cell in map units.

        Raises:
            ValueError: If either dimension is not positive.
        """
        if grid_size <= 0 or cell_size <= 0:
            raise ValueError("grid_size and cell_size must be positive")
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.map_size = grid_size * cell_size

    def is_on_street(self, x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line).

        Args:
            x: x coordinate.
            y: y coordinate.
        """
        return x % self.cell_size == 0 or y % self.cell_size == 0

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def next_step(self, x: int, y: int, tx: int, ty: int, speed: int) -> StepResult:
        """Advance up to ``speed`` units toward a target along the streets.

        Horizontal movement is completed before vertical movement, so the
        rider always stays on a street.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            speed: Maximum distance to travel this tick.

        Returns:
            A StepResult with the new position, the distance moved and the
            special-case flag.

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")

        special = x == tx and y != ty
        remaining = speed
        moved = 0
        nx, ny = x, y

        if nx != tx:
            step = min(abs(tx - nx), remaining)
            nx += step if tx > nx else -step
            moved += step
            remaining -= step

        if remaining > 0 and ny != ty:
            step = min(abs(ty - ny), remaining)
            ny += step if ty > ny else -step
            moved += step

        return StepResult(nx, ny, moved, special)

    def route_between(self, start: Point, end: Point) -> List[Point]:
        """Return the corner points of a right-angle route from start to end.

        The route goes horizontally first, then vertically.

        Args:
            start: Starting point.
            end: Destination point.

        Returns:
            List of corner points including start and end.
        """
        corner = (end[0], start[1])
        points: List[Point] = []
        for point in (start, corner, end):
            if not points or points[-1] != point:
                points.append(point)
        return points

    def plan_route(self, start: Point, stops: Sequence[Point]) -> List[Point]:
        """Plan a continuous route visiting the stops in the given order.

        This implements the multi-destination path for a rider's continuous
        trip (e.g. current position -> restaurant -> customer).

        Args:
            start: Starting point of the rider.
            stops: Ordered destinations.

        Returns:
            List of corner points of the full route, starting with ``start``.
        """
        points: List[Point] = [tuple(start)]
        current = tuple(start)
        for stop in stops:
            leg = self.route_between(current, tuple(stop))
            for point in leg[1:]:
                if points[-1] != point:
                    points.append(point)
            current = tuple(stop)
        return points

    def route_length(self, points: Sequence[Point]) -> int:
        """Return the total travelled length of a polyline of points."""
        return sum(self.manhattan(a, b) for a, b in zip(points, points[1:]))
