"""Grid-based path planning for the food delivery simulator.

The map is 800x800 units with 100-unit grid cells (8x8 cells). Points whose
coordinates are integer hundreds are intersections (restaurant and customer
locations). Any point with x or y on a grid line is a road point. Routes are
built from axis-aligned segments that always stay on streets, with at most
one right-angle turn per leg. A rider that starts inside a cell (for example
at a cell centre) first steps onto the nearest street.
"""

import random
from typing import Iterable, List, Sequence, Tuple

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = MAP_SIZE // CELL_SIZE  # 8 cells per side
NODE_LINES = tuple(range(0, MAP_SIZE + 1, CELL_SIZE))
SAMPLE_STEP = CELL_SIZE // 2

Point = Tuple[int, int]


def _step_toward(value: int, target: int, step: int) -> int:
    """Move a single coordinate toward a target by at most ``step``.

    Args:
        value: Current coordinate.
        target: Destination coordinate.
        step: Maximum distance to move (positive).

    Returns:
        int: The new coordinate.
    """
    if value == target:
        return value
    delta = target - value
    if abs(delta) <= step:
        return target
    return value + step if delta > 0 else value - step


class PathPlanner:
    """Compute street-following routes on the 8x8 grid.

    Special cases handled:
    * Targets directly above or below (or left/right of) the rider are
      reached by a single straight segment.
    * Riders starting off-street first step onto the nearest street.
    * Riders already on a street are never routed off-road: the corner is
      chosen on the rider's current street line.
    * Multi-stop trips are merged into one continuous waypoint list.
    """

    @staticmethod
    def snap_coordinate(value: float) -> int:
        """Snap a raw coordinate to the nearest grid line inside the map.

        Args:
            value: Raw coordinate (numeric).

        Returns:
            int: A multiple of ``CELL_SIZE`` in the range 0-800.
        """
        snapped = int(round(value / CELL_SIZE)) * CELL_SIZE
        return max(0, min(MAP_SIZE, snapped))

    @classmethod
    def snap_point(cls, point: Sequence[float]) -> Point:
        """Snap an (x, y) pair to the nearest intersection.

        Args:
            point: Two-element sequence of coordinates.

        Returns:
            tuple[int, int]: Snapped coordinates.
        """
        x, y = point
        return cls.snap_coordinate(x), cls.snap_coordinate(y)

    @staticmethod
    def in_bounds(x: int, y: int) -> bool:
        """Return True if the point lies within the map.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            bool: Whether the point is inside 0-800 on both axes.
        """
        return 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE

    @classmethod
    def is_road(cls, x: int, y: int) -> bool:
        """Return True if the point lies on a street.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            bool: True when x or y is a grid line and the point is in bounds.
        """
        return cls.in_bounds(x, y) and (x % CELL_SIZE == 0 or y % CELL_SIZE == 0)

    @staticmethod
    def is_intersection(x: int, y: int) -> bool:
        """Return True if both coordinates are integer hundreds.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            bool: True for restaurant/customer grid points.
        """
        return x % CELL_SIZE == 0 and y % CELL_SIZE == 0

    @staticmethod
    def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
        """Return the Manhattan (street) distance between two points.

        Args:
            a: First point.
            b: Second point.

        Returns:
            int: ``|ax-bx| + |ay-by|``.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def is_aligned(a: Sequence[int], b: Sequence[int]) -> bool:
        """Return True when two points share an x or y line (above/below/beside).

        Args:
            a: First point.
            b: Second point.

        Returns:
            bool: Whether a straight segment joins the points.
        """
        return a[0] == b[0] or a[1] == b[1]

    def build_route(self, start: Sequence[int], target: Sequence[int]) -> List[Point]:
        """Build the waypoint list from a start point to a target.

        If the start is inside a cell (off every street), the first waypoint
        is the nearest street point reached by a straight move. Otherwise
        straight moves are used when aligned, and a single right-angle corner
        is inserted on the street the rider currently occupies.

        Args:
            start: Current rider position.
            target: Destination intersection.

        Returns:
            list[tuple[int, int]]: Waypoints to visit in order; empty when
            already at the target.
        """
        sx, sy = int(start[0]), int(start[1])
        tx, ty = int(target[0]), int(target[1])
        if (sx, sy) == (tx, ty):
            return []
        if sx % CELL_SIZE != 0 and sy % CELL_SIZE != 0:
            entry = (sx, self.snap_coordinate(sy))
            return [entry] + self.build_route(entry, (tx, ty))
        if sx == tx or sy == ty:
            return [(tx, ty)]
        if sy % CELL_SIZE == 0:
            corner = (tx, sy)  # travel along the horizontal street first
        else:
            corner = (sx, ty)  # currently on a vertical street
        return [corner, (tx, ty)]

    def build_trip(self, start: Sequence[int], stops: Iterable[Sequence[int]]) -> List[Point]:
        """Merge several legs into one continuous waypoint list.

        Args:
            start: Starting position.
            stops: Ordered destinations (e.g. restaurant, then customer).

        Returns:
            list[tuple[int, int]]: Combined waypoints.
        """
        waypoints: List[Point] = []
        current = (int(start[0]), int(start[1]))
        for stop in stops:
            leg = self.build_route(current, stop)
            waypoints.extend(leg)
            current = (int(stop[0]), int(stop[1]))
        return waypoints

    @staticmethod
    def route_length(start: Sequence[int], waypoints: Sequence[Sequence[int]]) -> int:
        """Total street distance of a waypoint list.

        Args:
            start: Starting position.
            waypoints: Waypoints as returned by ``build_route``/``build_trip``.

        Returns:
            int: Summed Manhattan distance across legs.
        """
        total = 0
        current = start
        for point in waypoints:
            total += PathPlanner.manhattan(current, point)
            current = point
        return total

    @staticmethod
    def expand_path(
        start: Sequence[int],
        waypoints: Sequence[Sequence[int]],
        step: int = SAMPLE_STEP,
    ) -> List[Point]:
        """Sample a waypoint list into points for map drawing.

        Args:
            start: Starting position.
            waypoints: Waypoints to traverse.
            step: Sampling distance in map units.

        Returns:
            list[tuple[int, int]]: Sampled points along the route.
        """
        points: List[Point] = []
        cx, cy = int(start[0]), int(start[1])
        for wx, wy in waypoints:
            while (cx, cy) != (wx, wy):
                if cx != wx:
                    cx = _step_toward(cx, wx, step)
                else:
                    cy = _step_toward(cy, wy, step)
                points.append((cx, cy))
        return points

    @staticmethod
    def random_road_point(rng=random) -> Point:
        """Pick a random point on a street for initial rider placement.

        Args:
            rng: Random generator providing ``random``, ``choice`` and ``randint``.

        Returns:
            tuple[int, int]: A road point inside the map.
        """
        if rng.random() < 0.5:
            y = rng.choice(NODE_LINES)
            x = rng.randint(0, MAP_SIZE)
        else:
            x = rng.choice(NODE_LINES)
            y = rng.randint(0, MAP_SIZE)
        return x, y
