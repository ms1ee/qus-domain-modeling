"""Grid-based path planning for the 800x800 map.

Streets are the grid lines where the x or y coordinate is a multiple of 100.
Routes are built from axis-aligned segments that prefer to stay on streets,
with right-angle turns at a single corner point.
"""

from typing import List, Sequence, Tuple

Point = Tuple[int, int]

CELL_SIZE = 100
MAP_SIZE = 800


class PathPlanner:
    """Stateless helper that computes street-following routes."""

    @staticmethod
    def is_on_street(point: Point) -> bool:
        """Return True if the point lies on a street (grid line).

        Args:
            point: ``(x, y)`` coordinate.

        Returns:
            True when x or y is a multiple of the cell size.
        """
        x, y = point
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def _nearest_street(value: int) -> int:
        """Return the grid line nearest to ``value`` clamped to the map.

        Args:
            value: A coordinate along one axis.

        Returns:
            The nearest multiple of ``CELL_SIZE`` within the map bounds.
        """
        snapped = int(round(value / CELL_SIZE)) * CELL_SIZE
        return max(0, min(MAP_SIZE, snapped))

    @staticmethod
    def plan(start: Point, target: Point) -> List[Point]:
        """Compute the waypoints from ``start`` to ``target`` (excluding start).

        Special cases:
          * Target directly above/below/beside the start: a straight line.
          * Start already at the target: an empty list.
          * Off-street start: first move to the nearest street line.

        Args:
            start: Current ``(x, y)`` position.
            target: Destination ``(x, y)`` position.

        Returns:
            List of axis-aligned waypoints; the last element is ``target``.
            Empty when no movement is required.
        """
        sx, sy = int(start[0]), int(start[1])
        tx, ty = int(target[0]), int(target[1])
        if (sx, sy) == (tx, ty):
            return []

        if sx == tx or sy == ty:
            waypoints = [(tx, ty)]
        elif sy % CELL_SIZE == 0:
            # Travel along the horizontal street first, then turn onto x = tx.
            waypoints = [(tx, sy), (tx, ty)]
        elif sx % CELL_SIZE == 0:
            # Travel along the vertical street first, then turn onto y = ty.
            waypoints = [(sx, ty), (tx, ty)]
        else:
            street_y = PathPlanner._nearest_street(sy)
            waypoints = [(sx, street_y), (tx, street_y), (tx, ty)]

        result: List[Point] = []
        prev = (sx, sy)
        for point in waypoints:
            if point != prev:
                result.append(point)
                prev = point
        return result

    @staticmethod
    def step_towards(pos: Point, target: Point, distance: int) -> Point:
        """Move ``pos`` toward ``target`` by at most ``distance`` units.

        Movement is performed along one axis at a time so that paths made of
        axis-aligned segments are followed exactly.

        Args:
            pos: Current ``(x, y)`` position.
            target: Waypoint to approach.
            distance: Maximum number of units to move.

        Returns:
            The new ``(x, y)`` position.
        """
        x, y = pos
        dx = target[0] - x
        dy = target[1] - y
        if distance <= 0:
            return (x, y)
        if dx != 0:
            move = min(distance, abs(dx))
            x += move if dx > 0 else -move
        elif dy != 0:
            move = min(distance, abs(dy))
            y += move if dy > 0 else -move
        return (x, y)

    @staticmethod
    def route_points(start: Point, stops: Sequence[Point]) -> List[Point]:
        """Build the full polyline from ``start`` through every stop in order.

        Args:
            start: Starting ``(x, y)`` position.
            stops: Ordered destinations (for example restaurant, then customer).

        Returns:
            List of points beginning with ``start``.
        """
        points: List[Point] = [(int(start[0]), int(start[1]))]
        current = points[0]
        for stop in stops:
            stop_pt = (int(stop[0]), int(stop[1]))
            for waypoint in PathPlanner.plan(current, stop_pt):
                points.append(waypoint)
            current = stop_pt
        return points

    @staticmethod
    def route_length(points: Sequence[Point]) -> int:
        """Return the total Manhattan length of a polyline.

        Args:
            points: Polyline vertices.

        Returns:
            Sum of segment lengths.
        """
        total = 0
        for a, b in zip(points, points[1:]):
            total += abs(b[0] - a[0]) + abs(b[1] - a[1])
        return total
