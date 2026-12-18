"""Grid-based path planning for the food delivery simulator.

The 800x800 map is divided into an 8x8 grid of 100x100 unit cells. Streets
run through the cell centres, so every route point is a street intersection
with coordinates ``100 * k + 50``. All movement is axis aligned and
horizontal-first, which keeps riders on street lines and produces right-angle
turns only at intersections.
"""

from typing import Iterable, List, Sequence, Tuple

GRID_SIZE = 8
CELL_SIZE = 100
MAP_SIZE = GRID_SIZE * CELL_SIZE
CENTER_OFFSET = CELL_SIZE // 2

Point = Tuple[int, int]


class PathPlanner:
    """Static helpers for coordinate conversion, routing and movement."""

    @staticmethod
    def grid_index(value: int) -> int:
        """Return the grid index (0-7) that contains coordinate ``value``.

        Boundary coordinates (for example 800) are clamped into the last
        cell, and out-of-range values are clamped into the map.

        Args:
            value: A coordinate along one axis.

        Returns:
            The cell index in the range 0..GRID_SIZE-1.
        """
        index = int(value) // CELL_SIZE
        return max(0, min(GRID_SIZE - 1, index))

    @staticmethod
    def to_center(value: int) -> int:
        """Convert a coordinate to the centre of its grid cell.

        Implements ``center = (grid // 100) * 100 + 50`` with boundary clamping.

        Args:
            value: A coordinate along one axis.

        Returns:
            The cell centre coordinate.
        """
        return PathPlanner.grid_index(value) * CELL_SIZE + CENTER_OFFSET

    @staticmethod
    def snap(x: int, y: int) -> Point:
        """Snap an (x, y) point to the centre of its grid cell.

        Args:
            x: Horizontal coordinate.
            y: Vertical coordinate.

        Returns:
            The snapped (x, y) tuple.
        """
        return (PathPlanner.to_center(x), PathPlanner.to_center(y))

    @staticmethod
    def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
        """Return the street (Manhattan) distance between two points.

        Args:
            a: First point as (x, y).
            b: Second point as (x, y).

        Returns:
            The sum of absolute coordinate differences.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def is_direct(x: int, y: int, tx: int, ty: int) -> bool:
        """Return True when the target lies directly above, below, left or right.

        Such targets are reached by a straight-line move without turns.

        Args:
            x, y: Current position.
            tx, ty: Target position.

        Returns:
            True if both points share a row or a column.
        """
        return x == tx or y == ty

    @staticmethod
    def plan_route(points: Iterable[Sequence[int]]) -> List[Point]:
        """Expand a sequence of stops into a street-following polyline.

        Between consecutive stops the route moves horizontally first and then
        vertically, inserting a right-angle corner point when necessary.

        Args:
            points: Ordered stops, for example [rider, restaurant, customer].

        Returns:
            The polyline as a list of (x, y) tuples.
        """
        route: List[Point] = []
        for raw in points:
            nxt = (int(raw[0]), int(raw[1]))
            if not route:
                route.append(nxt)
                continue
            cur = route[-1]
            if cur == nxt:
                continue
            if cur[0] != nxt[0] and cur[1] != nxt[1]:
                route.append((nxt[0], cur[1]))  # right-angle corner
            route.append(nxt)
        return route

    @staticmethod
    def route_length(route: Sequence[Sequence[int]]) -> int:
        """Return the total street length of a polyline.

        Args:
            route: Sequence of (x, y) points.

        Returns:
            Sum of Manhattan distances between consecutive points.
        """
        total = 0
        for prev, nxt in zip(route, route[1:]):
            total += PathPlanner.manhattan(prev, nxt)
        return total

    @staticmethod
    def next_position(x: int, y: int, tx: int, ty: int, speed: int) -> Point:
        """Compute the position reached after one tick of movement.

        The rider first moves horizontally along its current street until
        the target column is reached, then vertically. A target directly
        above or below is reached by a straight vertical move. The step never
        overshoots the target.

        Args:
            x, y: Current position.
            tx, ty: Target position.
            speed: Maximum distance (units) travelled in this tick.

        Returns:
            The new (x, y) position.
        """
        if speed <= 0:
            return (x, y)
        remaining = int(speed)
        nx, ny = x, y
        if x != tx:
            step = min(remaining, abs(tx - x))
            nx = x + step if tx > x else x - step
            remaining -= step
        if remaining > 0 and nx == tx and ny != ty:
            step = min(remaining, abs(ty - ny))
            ny = ny + step if ty > ny else ny - step
        return (nx, ny)

    @staticmethod
    def is_blocked(rider, nx: int, ny: int, riders: Iterable) -> bool:
        """Check whether the next step of ``rider`` is occupied by another rider.

        Conflict avoidance uses a strict priority: a moving rider yields to
        moving riders with a lower ``rider_id`` only. Because every blocker
        has a lower ID, waiting chains can never form a cycle, so deadlock is
        impossible. Idle riders never block movement.

        Args:
            rider: The rider that wants to move.
            nx, ny: The intended next position.
            riders: All riders in the system.

        Returns:
            True if the rider must wait this tick.
        """
        for other in riders:
            if other is rider or other.rider_id > rider.rider_id:
                continue
            if not other.orders:
                continue
            if (other.x, other.y) == (nx, ny):
                return True
        return False
