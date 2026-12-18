"""Grid-based path planning for riders.

The city is an 800x800 unit map divided into 8x8 cells of 100x100 units.
Streets run along grid lines (x or y divisible by 100). Routes are made of
axis-aligned legs only (right-angle turns). When a corner must be chosen,
the planner prefers the option whose legs lie on streets. Riders that are
directly above, below, left or right of their target take a straight line
(the "special case").
"""

from typing import List, Sequence, Tuple

Point = Tuple[int, int]

GRID_SIZE = 800
CELL_SIZE = 100


class PathPlanner:
    """Plans and steps through axis-aligned routes on the street grid."""

    planning_strategy = "street-first right-angle routing"

    @staticmethod
    def is_street_x(x: int) -> bool:
        """Return True if the vertical line at ``x`` is a street."""
        return int(x) % CELL_SIZE == 0

    @staticmethod
    def is_street_y(y: int) -> bool:
        """Return True if the horizontal line at ``y`` is a street."""
        return int(y) % CELL_SIZE == 0

    @classmethod
    def is_on_street(cls, point: Point) -> bool:
        """Return True if ``point`` lies on any street (grid line)."""
        return cls.is_street_x(point[0]) or cls.is_street_y(point[1])

    @staticmethod
    def is_aligned(a: Point, b: Point) -> bool:
        """Return True if ``b`` is directly above/below/left/right of ``a``.

        This identifies the special case where a straight-line move is used.
        """
        return a[0] == b[0] or a[1] == b[1]

    @classmethod
    def plan_route(cls, start: Point, stops: Sequence[Point]) -> List[Point]:
        """Build the waypoint list visiting ``stops`` in order from ``start``.

        Args:
            start: Current position of the rider.
            stops: Destinations to visit in order (e.g. restaurant, customer).

        Returns:
            A list of waypoints. Each waypoint is reached by an axis-aligned
            leg. Stops equal to the current position are skipped, so the list
            may be empty.
        """
        waypoints: List[Point] = []
        current = (int(start[0]), int(start[1]))
        for raw in stops:
            stop = (int(raw[0]), int(raw[1]))
            if stop == current:
                continue
            if cls.is_aligned(current, stop):
                # Special case: directly above/below/beside -> straight line.
                waypoints.append(stop)
            else:
                corner_a = (stop[0], current[1])  # horizontal first
                corner_b = (current[0], stop[1])  # vertical first
                score_a = int(cls.is_street_y(current[1])) + int(
                    cls.is_street_x(stop[0])
                )
                score_b = int(cls.is_street_x(current[0])) + int(
                    cls.is_street_y(stop[1])
                )
                corner = corner_b if score_b > score_a else corner_a
                waypoints.append(corner)
                waypoints.append(stop)
            current = stop
        return waypoints

    @staticmethod
    def advance(
        x: int, y: int, waypoints: Sequence[Point], speed: int
    ) -> Tuple[int, int, List[Point]]:
        """Move a position along ``waypoints`` by at most ``speed`` units.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            waypoints: Remaining waypoints to follow.
            speed: Maximum Manhattan distance to travel this tick.

        Returns:
            A tuple ``(new_x, new_y, remaining_waypoints)``.
        """
        budget = max(0, int(speed))
        remaining = list(waypoints)
        while remaining and budget > 0:
            tx, ty = remaining[0]
            if x == tx and y == ty:
                remaining.pop(0)
                continue
            if x != tx:
                step = min(budget, abs(tx - x))
                x += step if tx > x else -step
            else:
                step = min(budget, abs(ty - y))
                y += step if ty > y else -step
            budget -= step
            if x == tx and y == ty:
                remaining.pop(0)
        return x, y, remaining

    @staticmethod
    def route_length(start: Point, waypoints: Sequence[Point]) -> int:
        """Return the total Manhattan length of a route in units."""
        total = 0
        cx, cy = int(start[0]), int(start[1])
        for wx, wy in waypoints:
            total += abs(wx - cx) + abs(wy - cy)
            cx, cy = wx, wy
        return total

    @staticmethod
    def route_points(start: Point, waypoints: Sequence[Point]) -> List[Point]:
        """Expand a route into every integer point it passes through.

        Used for drawing the route on the ASCII map.
        """
        cx, cy = int(start[0]), int(start[1])
        points: List[Point] = [(cx, cy)]
        for wx, wy in waypoints:
            while cx != wx:
                cx += 1 if wx > cx else -1
                points.append((cx, cy))
            while cy != wy:
                cy += 1 if wy > cy else -1
                points.append((cx, cy))
        return points
