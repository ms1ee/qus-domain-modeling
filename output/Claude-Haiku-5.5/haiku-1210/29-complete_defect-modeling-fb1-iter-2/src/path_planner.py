"""Grid-based path planning for the food delivery simulator.

The map is 800x800 units divided into 8x8 cells of 100x100 units. Streets
run along the grid lines (x or y is a multiple of the cell size). Cell
centers (``100k + 50``) are the pickup and delivery points. Routes travel
along streets and make right-angle turns; the final approach enters the
target cell center in a straight line.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence, Set, Tuple

from config import CONFIG

LOGGER = logging.getLogger("dispatch.path")

Point = Tuple[int, int]


def map_size() -> int:
    """Return the map edge length in units."""
    return int(CONFIG["map_size"])


def cell_size() -> int:
    """Return the edge length of one grid cell in units."""
    return int(CONFIG["cell_size"])


def grid_dimension() -> int:
    """Return the number of grid cells per row/column (8 by default)."""
    return map_size() // cell_size()


def validate_coordinate(value: object) -> int:
    """Validate a single coordinate.

    Args:
        value: Candidate coordinate.

    Returns:
        The coordinate as an int.

    Raises:
        ValueError: If the value is not an integer or is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= map_size():
        raise ValueError(
            f"coordinate {value} out of range 0-{map_size()}"
        )
    return value


def cell_index(value: int) -> int:
    """Return the grid index (0-7) containing a coordinate value.

    Values equal to the map edge are assigned to the last cell.
    """
    index = int(value) // cell_size()
    return max(0, min(index, grid_dimension() - 1))


def snap_to_grid_center(x: int, y: int) -> Point:
    """Convert a coordinate to the center of its grid cell.

    Implements ``center_x = (grid_x // 100) * 100 + 50``.

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        The (center_x, center_y) tuple.
    """
    size = cell_size()
    center_x = cell_index(x) * size + size // 2
    center_y = cell_index(y) * size + size // 2
    return center_x, center_y


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def route_length(start: Point, points: Sequence[Point]) -> int:
    """Return the total Manhattan length of a polyline starting at ``start``.

    Args:
        start: First point of the polyline.
        points: Subsequent waypoints.

    Returns:
        Total length in units (0 if there are no waypoints).
    """
    total = 0
    previous = start
    for point in points:
        total += manhattan(previous, point)
        previous = point
    return total


@dataclass
class Cell:
    """One cell of the 8x8 grid.

    Attributes:
        grid_x: Column index (0-7).
        grid_y: Row index (0-7).
        center_x: X coordinate of the cell center.
        center_y: Y coordinate of the cell center.
        is_street: True because every cell is bounded by streets.
    """

    grid_x: int
    grid_y: int
    center_x: int
    center_y: int
    is_street: bool = True


class GridMap:
    """Read-only description of the 8x8 grid.

    Values are read from the configuration on access so that configuration
    loaded after import is respected.
    """

    @property
    def size(self) -> int:
        """Number of cells per row/column."""
        return grid_dimension()

    @property
    def cell_size(self) -> int:
        """Edge length of a cell in units."""
        return cell_size()

    def cell(self, x: int, y: int) -> Cell:
        """Return the cell containing the coordinate (x, y)."""
        gx = cell_index(x)
        gy = cell_index(y)
        center_x, center_y = snap_to_grid_center(x, y)
        return Cell(gx, gy, center_x, center_y, True)

    def all_cells(self) -> List[Cell]:
        """Return all 64 cells in row-major order."""
        size = self.cell_size
        return [
            Cell(gx, gy, gx * size + size // 2, gy * size + size // 2, True)
            for gy in range(self.size)
            for gx in range(self.size)
        ]

    def is_street_point(self, x: int, y: int) -> bool:
        """Return True if the point lies on a street grid line."""
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def nearest_intersection(self, x: int, y: int) -> Point:
        """Return the street intersection at the lower-left corner of the
        cell containing (x, y)."""
        size = self.cell_size
        ix = min(int(x) // size, self.size) * size
        iy = min(int(y) // size, self.size) * size
        return ix, iy


def _compact(start: Point, points: Iterable[Point]) -> List[Point]:
    """Remove consecutive duplicates and the start point from a path."""
    result: List[Point] = []
    previous = start
    for point in points:
        if point != previous:
            result.append(point)
            previous = point
    return result


class PathPlanner:
    """Plans axis-aligned routes that prefer street lines.

    Attributes:
        avoid_conflicts: When True, corner choices avoid positions occupied
            by other riders if an alternative exists.
        grid: The grid description used for planning.
    """

    def __init__(self, avoid_conflicts: bool = True) -> None:
        """Create a planner.

        Args:
            avoid_conflicts: Whether to use occupancy-aware corner selection.
        """
        self.avoid_conflicts = avoid_conflicts
        self.grid = GridMap()

    def is_straight(self, start: Point, target: Point) -> bool:
        """Return True if target is directly above/below or beside start.

        This is the special case handled with a straight-line movement.
        """
        return start != target and (
            start[0] == target[0] or start[1] == target[1]
        )

    def plan_route(
        self,
        start: Point,
        target: Point,
        occupied: Optional[Iterable[Point]] = None,
    ) -> List[Point]:
        """Plan waypoints from ``start`` to ``target``.

        The route goes from the start to the nearest street intersection,
        follows streets to the intersection nearest the target, then makes
        the final approach into the target. The start point is not included
        in the result; the target is always the last element (unless the
        start already equals the target, in which case the result is empty).

        Args:
            start: Current position.
            target: Destination position.
            occupied: Positions currently used by other riders.

        Returns:
            List of waypoints.
        """
        start = (int(start[0]), int(start[1]))
        target = (int(target[0]), int(target[1]))
        if start == target:
            return []
        if self.is_straight(start, target):
            return [target]

        occupied_set: Set[Point] = set(occupied or ())
        entry = self.grid.nearest_intersection(start[0], start[1])
        exit_point = self.grid.nearest_intersection(target[0], target[1])

        waypoints: List[Point] = [(entry[0], start[1]), entry]
        if entry != exit_point:
            corner_a = (exit_point[0], entry[1])
            corner_b = (entry[0], exit_point[1])
            corner = corner_a
            if (
                self.avoid_conflicts
                and corner_a in occupied_set
                and corner_b not in occupied_set
            ):
                corner = corner_b
            waypoints.append(corner)
            waypoints.append(exit_point)
        waypoints.append((target[0], exit_point[1]))
        waypoints.append(target)
        return _compact(start, waypoints)

    def plan_full_route(
        self, start: Point, restaurant: Point, customer: Point
    ) -> List[Point]:
        """Plan the continuous path start -> restaurant -> customer.

        Args:
            start: Rider position.
            restaurant: Pickup position.
            customer: Delivery position.

        Returns:
            Polyline beginning with ``start`` (always non-empty).
        """
        origin: Point = (int(start[0]), int(start[1]))
        full: List[Point] = [origin]
        full.extend(self.plan_route(origin, restaurant))
        full.extend(self.plan_route(restaurant, customer))
        return _compact(origin, full[1:]) and [origin] + _compact(
            origin, full[1:]
        ) or [origin]

    def advance(
        self, x: int, y: int, path: Sequence[Point], speed: int
    ) -> Tuple[int, int, List[Point], int]:
        """Move along ``path`` by up to ``speed`` units.

        Args:
            x: Current X coordinate.
            y: Current Y coordinate.
            path: Remaining waypoints; the first element is the next target.
            speed: Maximum movement distance this tick.

        Returns:
            Tuple (new_x, new_y, remaining_path, distance_moved).
        """
        remaining = max(0, int(speed))
        moved = 0
        points = list(path)
        while remaining > 0 and points:
            tx, ty = points[0]
            if (x, y) == (tx, ty):
                points.pop(0)
                continue
            if x != tx:
                step = min(remaining, abs(tx - x))
                x += step if tx > x else -step
            else:
                step = min(remaining, abs(ty - y))
                y += step if ty > y else -step
            remaining -= step
            moved += step
            if (x, y) == (tx, ty):
                points.pop(0)
        return x, y, points, moved
