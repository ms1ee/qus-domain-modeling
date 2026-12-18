"""Grid-based path planning for the food delivery simulator.

The map is an 800x800 coordinate system. Streets lie on every grid line,
i.e. every point whose x or y coordinate is a multiple of 100. Riders always
travel along streets: they first move horizontally to the target column and
then vertically, which keeps them on a street at every tick.
"""

import math

CELL_SIZE = 100
MAP_MIN = 0
MAP_MAX = 800


class PathPlanner:
    """Pathfinding helpers that prioritise movement along streets."""

    @staticmethod
    def is_street_point(x, y):
        """Return True when the point lies on a street (grid line).

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            True if x or y is aligned with a grid line.
        """
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def is_special_case(x, y, tx, ty):
        """Return True when the rider is directly above/below or beside the target.

        In this situation the rider moves in a straight line toward the target
        and no turn is required.

        Args:
            x: Current X coordinate.
            y: Current Y coordinate.
            tx: Target X coordinate.
            ty: Target Y coordinate.

        Returns:
            True for a straight-line approach (same column or same row).
        """
        return x == tx or y == ty

    @staticmethod
    def next_position(x, y, tx, ty, speed):
        """Compute the position reached after one tick of movement.

        Movement is horizontal first (along the current street), then vertical
        once the column matches the target. The rider can travel up to
        ``speed`` units; it stops early when the target is reached.

        Args:
            x: Current X coordinate.
            y: Current Y coordinate.
            tx: Target X coordinate.
            ty: Target Y coordinate.
            speed: Maximum distance travelled this tick.

        Returns:
            Tuple ``(new_x, new_y)``.
        """
        remaining = max(0, int(speed))
        cx, cy = x, y
        while remaining > 0 and (cx, cy) != (tx, ty):
            if cx != tx:
                step = min(remaining, abs(tx - cx))
                cx += step if tx > cx else -step
            else:
                step = min(remaining, abs(ty - cy))
                cy += step if ty > cy else -step
            remaining -= step
        return cx, cy

    @staticmethod
    def plan_route(start, end):
        """Return an axis-aligned street route from ``start`` to ``end``.

        The route contains at most one right-angle turn.

        Args:
            start: Tuple ``(x, y)`` of the starting point.
            end: Tuple ``(x, y)`` of the destination.

        Returns:
            List of waypoints including both endpoints.
        """
        sx, sy = start
        ex, ey = end
        path = [(sx, sy)]
        if sx != ex:
            corner = (ex, sy)
            if corner != path[-1] and corner != (ex, ey) or (sy != ey and corner != path[-1]):
                path.append(corner)
        if (ex, ey) != path[-1]:
            path.append((ex, ey))
        return path

    @classmethod
    def plan_multi_route(cls, points):
        """Plan a continuous route through several destinations in order.

        Args:
            points: List of ``(x, y)`` tuples; the first is the start point.

        Returns:
            List of waypoints covering all legs of the journey.
        """
        if not points:
            return []
        full = [points[0]]
        for point in points[1:]:
            leg = cls.plan_route(full[-1], point)
            full.extend(leg[1:])
        return full

    @staticmethod
    def path_length(waypoints):
        """Return the total Manhattan length of a waypoint list.

        Args:
            waypoints: List of ``(x, y)`` tuples.

        Returns:
            Total distance in map units.
        """
        total = 0
        for (x1, y1), (x2, y2) in zip(waypoints, waypoints[1:]):
            total += abs(x2 - x1) + abs(y2 - y1)
        return total

    @staticmethod
    def ticks_needed(distance, speed):
        """Return the number of ticks needed to cover a distance.

        Args:
            distance: Distance in map units.
            speed: Speed in units per tick.

        Returns:
            Ceiling of ``distance / speed`` (0 when speed is not positive).
        """
        if speed <= 0:
            return 0
        return int(math.ceil(distance / speed))
