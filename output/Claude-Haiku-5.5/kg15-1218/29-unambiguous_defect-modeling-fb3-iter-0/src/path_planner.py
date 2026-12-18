"""Grid-based path planning on the 800x800 street network.

The map is an 8x8 grid of 100x100 cells. Streets lie on the lattice lines
whose x or y coordinate is a multiple of 100. Restaurant and customer
locations sit on lattice intersections.
"""

import math
from dataclasses import dataclass, field
from typing import List, Sequence, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE          # 8 cells per side
NODES_PER_SIDE = GRID_CELLS + 1             # 9 lattice nodes per side


def clamp_coordinate(value: int) -> int:
    """Clamp a coordinate into the map range [0, MAP_SIZE].

    Args:
        value: Raw coordinate.

    Returns:
        Integer coordinate within bounds.
    """
    return max(0, min(MAP_SIZE, int(value)))


def snap_to_grid(value: int) -> int:
    """Snap a coordinate to the nearest multiple of CELL_SIZE within bounds.

    Args:
        value: Raw coordinate.

    Returns:
        Lattice coordinate (a multiple of 100 in 0..800).
    """
    clamped = clamp_coordinate(value)
    snapped = ((clamped + CELL_SIZE // 2) // CELL_SIZE) * CELL_SIZE
    return min(MAP_SIZE, snapped)


def cell_index(value: int) -> int:
    """Return the grid cell index (0..7) containing a coordinate."""
    return min(GRID_CELLS - 1, clamp_coordinate(value) // CELL_SIZE)


def cell_center(value: int) -> int:
    """Return the center coordinate of the cell containing ``value``.

    Implements ``center = (value // 100) * 100 + 50`` with boundary clamping.
    """
    return cell_index(value) * CELL_SIZE + CELL_SIZE // 2


def is_valid_point(x: int, y: int) -> bool:
    """Return True when both coordinates lie within the map."""
    return 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE


def is_road(x: int, y: int) -> bool:
    """Return True when the point lies on a street (a grid line)."""
    return is_valid_point(x, y) and (x % CELL_SIZE == 0 or y % CELL_SIZE == 0)


def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def estimate_ticks(distance: int, speed: int) -> int:
    """Return the number of ticks needed to cover ``distance`` at ``speed``.

    Raises:
        ValueError: If speed is not positive.
    """
    if speed <= 0:
        raise ValueError("speed must be positive")
    return int(math.ceil(distance / speed))


def _sign(value: int) -> int:
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


@dataclass
class Route:
    """A planned route through the street network.

    Attributes:
        path_points: Ordered lattice points from start to finish.
        total_distance: Total travelled Manhattan distance in units.
        estimated_ticks: Estimated number of ticks at the given speed.
    """

    path_points: List[Point] = field(default_factory=list)
    total_distance: int = 0
    estimated_ticks: int = 0


class PathPlanner:
    """Computes street-following movement steps and multi-stop routes."""

    def __init__(self, prioritize_streets: bool = True) -> None:
        """Create a planner.

        Args:
            prioritize_streets: When True, keep the rider on the street
                it currently occupies whenever possible.
        """
        self.prioritize_streets = prioritize_streets

    def next_position(self, x: int, y: int, tx: int, ty: int) -> Point:
        """Return the next unit position on the way from (x, y) to (tx, ty).

        Street-following moves are preferred. When the rider is not on a
        street (for example when placed off-grid by a caller), any move that
        reduces the Manhattan distance to the target is used so the rider
        always makes progress.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.

        Returns:
            The new (x, y) after one unit step.
        """
        if (x, y) == (tx, ty):
            return (x, y)
        candidates = []
        dx = _sign(tx - x)
        dy = _sign(ty - y)
        if dx:
            candidates.append(((x + dx, y), abs(tx - x)))
        if dy:
            candidates.append(((x, y + dy), abs(ty - y)))
        valid = [(point, remaining) for point, remaining in candidates
                 if is_road(point[0], point[1])]
        if not valid:
            # Fallback: no street move exists (rider off-grid); still progress.
            valid = candidates
        if not valid:
            return (x, y)
        if self.prioritize_streets:
            on_horizontal_street = y % CELL_SIZE == 0
            valid.sort(key=lambda item: (
                0 if (item[0][1] == y) == on_horizontal_street else 1,
                -item[1],
            ))
        else:
            valid.sort(key=lambda item: -item[1])
        return valid[0][0]

    def plan_route(self, points: Sequence[Point], speed: int) -> Route:
        """Plan one continuous route through consecutive points.

        Each point is snapped to the lattice. Consecutive points are joined by
        an L-shaped street path (horizontal first, then vertical).

        Args:
            points: Ordered waypoints, e.g. [rider, restaurant, customer].
            speed: Rider speed in units per tick.

        Returns:
            A Route with lattice path points, distance and tick estimate.
        """
        if not points:
            return Route()
        snapped = [(snap_to_grid(p[0]), snap_to_grid(p[1])) for p in points]
        path: List[Point] = [snapped[0]]
        total = 0
        for start, end in zip(snapped, snapped[1:]):
            current = start
            while current != end:
                if current[0] != end[0]:
                    current = (current[0] + _sign(end[0] - current[0]) * CELL_SIZE,
                               current[1])
                else:
                    current = (current[0],
                               current[1] + _sign(end[1] - current[1]) * CELL_SIZE)
                path.append(current)
                total += CELL_SIZE
        ticks = estimate_ticks(total, speed) if speed > 0 and total else 0
        return Route(path_points=path, total_distance=total, estimated_ticks=ticks)
