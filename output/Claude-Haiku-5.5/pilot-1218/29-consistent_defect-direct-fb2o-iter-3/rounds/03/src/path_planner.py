"""Grid-based path planning for riders on the street network.

The map is an 800x800 unit plane split into 8x8 cells of 100x100 units.
Streets lie on the grid lines (x or y is a multiple of 100). Restaurants and
customers are located at integer-hundred points (street intersections).
Riders only move along streets, using horizontal and vertical segments
joined by right-angle turns. A rider that starts off the streets (for example
at a cell centre) first steps onto the nearest street.

Deadlock avoidance: riders never block each other. Movement is never
suspended by another rider, so a deadlock cannot form; riders that share an
intersection simply pass through each other.
"""

from typing import List, Sequence, Tuple

Point = Tuple[int, int]

DEFAULT_CELL_SIZE = 100
DEFAULT_MAP_SIZE = 800


class PathPlanner:
    """Plans routes and advances riders along the street grid."""

    def __init__(self, cell_size: int = DEFAULT_CELL_SIZE,
                 map_size: int = DEFAULT_MAP_SIZE) -> None:
        """Create a planner.

        Args:
            cell_size: Edge length of one grid cell in map units.
            map_size: Edge length of the whole map in map units.
        """
        self.cell_size = cell_size
        self.map_size = map_size

    def is_on_street(self, point: Point) -> bool:
        """Return True if the point lies on a street (grid line)."""
        x, y = point
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_in_bounds(self, point: Point) -> bool:
        """Return True if the point lies inside the map."""
        x, y = point
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def _snap_to_street(self, point: Point) -> Point:
        """Return the nearest street point reachable by one axis move.

        Ties are resolved by moving along x.
        """
        x, y = point
        c = self.cell_size
        base_x = (x // c) * c
        base_y = (y // c) * c
        if x - base_x <= y - base_y:
            return (base_x, y)
        return (x, base_y)

    def plan(self, start: Point, target: Point) -> List[Point]:
        """Plan a street-following route from ``start`` to ``target``.

        If ``start`` is off the streets, the first waypoint is the nearest
        street point. Then:
            * Target on the same street line: a single straight segment.
            * Otherwise: one right-angle turn, taken on the street the rider
              is currently on (horizontal first if on a horizontal street,
              vertical first otherwise).

        Returns:
            List of corner points ending with ``target`` (empty if already
            there).
        """
        x, y = start
        tx, ty = target
        if (x, y) == (tx, ty):
            return []
        points: List[Point] = []
        if not self.is_on_street((x, y)):
            entry = self._snap_to_street((x, y))
            points.append(entry)
            x, y = entry
            if (x, y) == (tx, ty):
                return points
        if x == tx or y == ty:
            points.append((tx, ty))
            return points
        if y % self.cell_size == 0:
            corner = (tx, y)
        else:
            corner = (x, ty)
        points.append(corner)
        points.append((tx, ty))
        return points

    def plan_route(self, start: Point, stops: Sequence[Point]) -> List[Point]:
        """Plan a continuous route visiting ``stops`` in order.

        Args:
            start: Starting position.
            stops: Ordered destinations (restaurants and customers).

        Returns:
            Concatenated list of corner points for every leg.
        """
        points: List[Point] = []
        current = start
        for stop in stops:
            points.extend(self.plan(current, stop))
            current = stop
        return points

    def advance(self, position: Point, route: Sequence[Point],
                speed: int) -> Tuple[Point, List[Point]]:
        """Move along ``route`` by up to ``speed`` units.

        Args:
            position: Current (x, y) position.
            route: Remaining corner points.
            speed: Distance budget for this tick.

        Returns:
            Tuple of the new position and the remaining route.
        """
        x, y = position
        remaining = list(route)
        budget = int(speed)
        while budget > 0 and remaining:
            nx, ny = remaining[0]
            if x == nx:
                dist = abs(ny - y)
            elif y == ny:
                dist = abs(nx - x)
            else:
                # Waypoints produced by plan() are always axis-aligned.
                remaining.pop(0)
                continue
            if dist == 0:
                remaining.pop(0)
                continue
            if dist <= budget:
                x, y = nx, ny
                budget -= dist
                remaining.pop(0)
            else:
                if x == nx:
                    y += budget if ny > y else -budget
                else:
                    x += budget if nx > x else -budget
                budget = 0
        return (x, y), remaining


def route_length(start: Point, points: Sequence[Point]) -> int:
    """Return the total Manhattan length of a route starting at ``start``."""
    total = 0
    current = start
    for point in points:
        total += abs(point[0] - current[0]) + abs(point[1] - current[1])
        current = point
    return total
