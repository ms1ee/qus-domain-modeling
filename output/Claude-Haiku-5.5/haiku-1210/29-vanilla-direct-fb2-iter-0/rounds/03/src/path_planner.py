"""Grid-based path planning for the 8x8 food delivery map.

The map is an 800x800 coordinate system split into 8x8 cells of 100x100 units.
Grid lines (x or y multiple of 100) are streets. Restaurant and customer
locations are cell centers (``(v // 100) * 100 + 50``). Routes move only along
axis-aligned segments, always heading toward the destination: the rider first
reaches a street lying on the way to the target, travels along streets, and
then approaches the target from the nearest street on its side.
"""

import math
from typing import List, Sequence, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
CELLS_PER_SIDE = MAP_SIZE // CELL_SIZE
CELL_HALF = CELL_SIZE // 2


def clamp_coord(value: int) -> int:
    """Clamp a coordinate into the valid map range ``[0, MAP_SIZE]``.

    Args:
        value: Raw coordinate value.

    Returns:
        Integer coordinate within the map bounds.
    """
    return max(0, min(MAP_SIZE, int(value)))


def to_cell_index(value: int) -> int:
    """Return the grid cell index (0-7) that contains ``value``.

    Values at the far boundary (800) are assigned to the last cell.

    Args:
        value: Coordinate value.

    Returns:
        Cell index along one axis.
    """
    return min(clamp_coord(value) // CELL_SIZE, CELLS_PER_SIDE - 1)


def to_cell_center(value: int) -> int:
    """Convert a coordinate to the center of its grid cell.

    Implements ``center = (v // 100) * 100 + 50`` with boundary clamping.

    Args:
        value: Coordinate value.

    Returns:
        Center coordinate of the containing cell.
    """
    return to_cell_index(value) * CELL_SIZE + CELL_HALF


def snap_to_street(value: int) -> int:
    """Return the nearest street (grid line) coordinate to ``value``.

    Args:
        value: Coordinate value.

    Returns:
        Nearest multiple of 100 within the map bounds.
    """
    v = clamp_coord(value)
    return min(MAP_SIZE, ((v + CELL_HALF) // CELL_SIZE) * CELL_SIZE)


def street_toward(value: int, target: int) -> int:
    """Return the nearest street coordinate on the way from ``value`` to ``target``.

    If the nearest street in the target's direction lies beyond the target,
    the target coordinate itself is returned so the route never overshoots.

    Args:
        value: Current coordinate on one axis.
        target: Destination coordinate on the same axis.

    Returns:
        Coordinate between ``value`` and ``target`` (inclusive of ``target``).
    """
    v = clamp_coord(value)
    t = clamp_coord(target)
    if t == v:
        return v
    if t > v:
        street = ((v + CELL_SIZE - 1) // CELL_SIZE) * CELL_SIZE
    else:
        street = (v // CELL_SIZE) * CELL_SIZE
    street = min(MAP_SIZE, street)
    if abs(street - v) > abs(t - v):
        return t
    return street


def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point.
        b: Second point.

    Returns:
        Sum of absolute coordinate differences.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def path_length(origin: Sequence[int], path: Sequence[Point]) -> int:
    """Return the total travelled length of ``path`` starting at ``origin``.

    Args:
        origin: Starting point.
        path: Ordered waypoints.

    Returns:
        Total Manhattan length in units.
    """
    total = 0
    prev = (int(origin[0]), int(origin[1]))
    for point in path:
        total += manhattan(prev, point)
        prev = point
    return total


def estimate_ticks(length: int, speed: int) -> int:
    """Estimate the number of ticks needed to cover ``length`` units.

    Args:
        length: Distance in units.
        speed: Speed in units per tick (must be positive).

    Returns:
        Ceiling of ``length / speed``.
    """
    if length <= 0 or speed <= 0:
        return 0
    return int(math.ceil(length / speed))


class PathPlanner:
    """Plans axis-aligned routes that prefer travelling along streets.

    Special cases:
        * Start and goal share a row or column (rider directly above or below
          the target): a straight move is returned.
        * Start equals goal: an empty path is returned.
    """

    def is_special_case(self, start: Sequence[int], goal: Sequence[int]) -> bool:
        """Return True when start and goal are on the same row or column.

        Args:
            start: Starting point.
            goal: Target point.

        Returns:
            Whether a straight-line move is possible.
        """
        return start[0] == goal[0] or start[1] == goal[1]

    def plan(self, start: Sequence[int], goal: Sequence[int]) -> List[Point]:
        """Compute the waypoints from ``start`` to ``goal``.

        Every leg moves toward the goal on both axes (no detours away from the
        target). The route leaves the start along the axis that reaches a street
        sooner, follows the street lattice, and finally approaches the goal from
        the nearest street on its side.

        Args:
            start: Current position.
            goal: Destination position.

        Returns:
            List of waypoints (excluding ``start``). The last element is ``goal``
            unless the start already equals the goal, in which case the list is
            empty.
        """
        origin = (int(start[0]), int(start[1]))
        target = (int(goal[0]), int(goal[1]))
        if origin == target:
            return []
        if self.is_special_case(origin, target):
            return [target]

        sx, sy = origin
        gx, gy = target

        # Streets on the way from the start toward the goal.
        sxs = street_toward(sx, gx)
        sys_ = street_toward(sy, gy)
        # Streets on the way from the goal back toward the start.
        gxs = street_toward(gx, sx)
        gys = street_toward(gy, sy)

        if abs(sy - sys_) <= abs(sx - sxs):
            leave = [(sx, sys_), (sxs, sys_)]
        else:
            leave = [(sxs, sy), (sxs, sys_)]

        waypoints = leave + [
            (gxs, sys_),
            (gxs, gys),
            (gx, gys),
            target,
        ]
        path: List[Point] = []
        prev = origin
        for point in waypoints:
            if point != prev:
                path.append(point)
                prev = point
        return path
