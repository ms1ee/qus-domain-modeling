"""Grid-based path planning for riders on the 8x8 street map.

The map is an 800x800 coordinate system divided into 100x100 cells.  Lines at
multiples of 100 are streets.  Paths are built only from axis-aligned segments
and prefer travelling along streets.
"""

from typing import Any, Iterable, List, Optional, Sequence, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100


class PathPlanner:
    """Stateless helper that computes axis-aligned routes on the grid."""

    @staticmethod
    def nearest_street(value: int) -> int:
        """Return the street line (multiple of 100) closest to ``value``.

        Args:
            value: A coordinate in the range 0-800.

        Returns:
            The nearest street coordinate, clamped to the map range.
        """
        street = int(value / CELL_SIZE + 0.5) * CELL_SIZE
        return max(0, min(MAP_SIZE, street))

    @staticmethod
    def is_on_street(point: Point) -> bool:
        """Return True when the point lies on a street (grid line).

        Args:
            point: ``(x, y)`` coordinates.

        Returns:
            True if ``x`` or ``y`` is aligned with a grid line.
        """
        x, y = point
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @classmethod
    def plan(cls, start: Point, target: Point) -> List[Point]:
        """Compute the list of waypoints from ``start`` to ``target``.

        Special cases:
          * Start and target share an x or y coordinate (directly above or
            below / left or right): a straight segment is used.
          * Otherwise the route climbs to the nearest street row, travels
            horizontally along that street and then reaches the target.

        Args:
            start: Current rider position.
            target: Destination point.

        Returns:
            Ordered waypoints excluding ``start``; the last element is
            ``target``.  Empty when ``start == target``.
        """
        sx, sy = start
        tx, ty = target
        if start == target:
            return []
        if sx == tx or sy == ty:
            return [(tx, ty)]

        street_y = cls.nearest_street(sy)
        candidates: List[Point] = []
        if street_y != sy:
            candidates.append((sx, street_y))
        candidates.append((tx, street_y))
        candidates.append((tx, ty))

        path: List[Point] = []
        previous = start
        for point in candidates:
            if point != previous:
                path.append(point)
                previous = point
        return path

    @classmethod
    def plan_route(cls, start: Point, stops: Sequence[Point]) -> List[Point]:
        """Plan a continuous route visiting ``stops`` in order.

        Args:
            start: Starting position.
            stops: Ordered destinations (restaurants and customers).

        Returns:
            Concatenated waypoints for the whole route.
        """
        current = start
        points: List[Point] = []
        for stop in stops:
            points.extend(cls.plan(current, stop))
            current = stop
        return points

    @staticmethod
    def route_length(start: Point, points: Iterable[Point]) -> int:
        """Return the total Manhattan length of an axis-aligned route.

        Args:
            start: Starting point of the route.
            points: Waypoints following ``start``.

        Returns:
            Total travelled distance in map units.
        """
        total = 0
        current = start
        for point in points:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = point
        return total

    @staticmethod
    def is_occupied(point: Point, riders: Iterable[Any],
                    exclude: Optional[Any] = None) -> bool:
        """Return True if another rider currently stands on ``point``.

        Args:
            point: Position to test.
            riders: Iterable of rider objects exposing ``x`` and ``y``.
            exclude: Rider to ignore (usually the caller).

        Returns:
            True when a different rider occupies the point.
        """
        for rider in riders:
            if rider is exclude:
                continue
            if (rider.x, rider.y) == point:
                return True
        return False
