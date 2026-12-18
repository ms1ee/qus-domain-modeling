"""Grid-based path planning for the 800x800 map with 100x100 unit cells.

Streets are the grid lines where an x or y coordinate is a multiple of 100.
Restaurants and customers sit at cell centers (x or y = 50 mod 100), so the
planner routes riders to the nearest street intersection first and then
along streets, entering the target block only for the final leg.
"""

from __future__ import annotations

import math

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = 8

Point = tuple[int, int]


class PathPlanner:
    """Pure path-planning helpers. All methods are static and side-effect free."""

    @staticmethod
    def snap_to_street(point: Point) -> Point:
        """Return the street intersection nearest to ``point``.

        Args:
            point: (x, y) coordinate in map units.

        Returns:
            The nearest grid intersection, clamped to the map bounds.
        """
        x, y = point
        sx = ((x + CELL_SIZE // 2) // CELL_SIZE) * CELL_SIZE
        sy = ((y + CELL_SIZE // 2) // CELL_SIZE) * CELL_SIZE
        return (min(MAP_SIZE, max(0, sx)), min(MAP_SIZE, max(0, sy)))

    @staticmethod
    def is_on_street(point: Point) -> bool:
        """Return True when the point lies on a street (grid line)."""
        x, y = point
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def cell_of(point: Point) -> Point:
        """Return the (column, row) grid cell index containing ``point``."""
        x, y = point
        return (min(x, MAP_SIZE - 1) // CELL_SIZE, min(y, MAP_SIZE - 1) // CELL_SIZE)

    @staticmethod
    def plan(start: Point, target: Point) -> list[Point]:
        """Plan a street-first route from ``start`` to ``target``.

        Special cases:
            * Start equals target: no waypoints.
            * Target directly above or below (or left or right of) the start:
              a straight-line move to the target.

        General case:
            start -> nearest intersection of start -> nearest intersection of
            target -> target, with right-angle turns between consecutive points.

        Args:
            start: Current position.
            target: Destination position.

        Returns:
            Ordered list of waypoints, excluding ``start`` and ending at ``target``.
        """
        start = (int(start[0]), int(start[1]))
        target = (int(target[0]), int(target[1]))
        if start == target:
            return []
        if start[0] == target[0] or start[1] == target[1]:
            return [target]

        anchor_a = PathPlanner.snap_to_street(start)
        anchor_b = PathPlanner.snap_to_street(target)
        path: list[Point] = [start]
        for nxt in (anchor_a, anchor_b, target):
            cur = path[-1]
            if cur == nxt:
                continue
            if cur[0] != nxt[0] and cur[1] != nxt[1]:
                # Prefer moving along the street of the current intersection.
                if cur[0] % CELL_SIZE == 0:
                    corner = (cur[0], nxt[1])
                else:
                    corner = (nxt[0], cur[1])
                path.append(corner)
            path.append(nxt)
        return path[1:]

    @staticmethod
    def full_route(start: Point, restaurant: Point, customer: Point) -> list[Point]:
        """Build the continuous route start -> restaurant -> customer.

        Args:
            start: Rider's current position.
            restaurant: Restaurant cell-center position.
            customer: Customer cell-center position.

        Returns:
            List of points beginning with ``start``.
        """
        route: list[Point] = [(int(start[0]), int(start[1]))]
        current = route[0]
        for target in (restaurant, customer):
            for point in PathPlanner.plan(current, target):
                route.append(point)
            current = (int(target[0]), int(target[1]))
        return route

    @staticmethod
    def route_length(points: list[Point]) -> int:
        """Return the total Manhattan length of a polyline of points."""
        return sum(
            PathPlanner.manhattan(a, b) for a, b in zip(points, points[1:])
        )

    @staticmethod
    def estimate_ticks(length: int, speed: int) -> int:
        """Return the number of ticks needed to travel ``length`` units.

        Args:
            length: Route length in map units.
            speed: Rider speed in units per tick (must be positive).

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        return math.ceil(length / speed)

    @staticmethod
    def cells_on_route(points: list[Point]) -> set[Point]:
        """Return the set of (column, row) cells touched by a polyline.

        Segments are axis-aligned, so each one is walked unit by unit.
        """
        cells: set[Point] = set()
        if not points:
            return cells
        if len(points) == 1:
            cells.add(PathPlanner.cell_of(points[0]))
            return cells
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            x, y = x0, y0
            cells.add(PathPlanner.cell_of((x, y)))
            while (x, y) != (x1, y1):
                if x != x1:
                    x += 1 if x1 > x else -1
                else:
                    y += 1 if y1 > y else -1
                cells.add(PathPlanner.cell_of((x, y)))
        return cells
