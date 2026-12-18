"""Grid-based path planning for the food delivery dispatch simulator.

The map is an 800x800 unit plane divided into an 8x8 grid of 100x100 cells.
Streets lie on the grid lines: a point is on a street when its x or y
coordinate is a multiple of ``CELL_SIZE``.  Riders travel only along streets,
moving horizontally along horizontal streets and vertically along vertical
streets, turning at intersections (right-angle turns).  Riders never block
each other, which keeps the planner deadlock-free: shared streets simply allow
several riders to move through the same point in the same tick.
"""

import math

CELL_SIZE = 100
MAP_SIZE = 800
GRID_CELLS = MAP_SIZE // CELL_SIZE


def _sign(value):
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


def snap_to_street(value):
    """Return the nearest grid line (a multiple of ``CELL_SIZE``) within the map.

    Args:
        value: A coordinate value in the range 0-800.

    Returns:
        The nearest street coordinate, clamped to 0-800.
    """
    snapped = int(round(value / CELL_SIZE)) * CELL_SIZE
    return max(0, min(MAP_SIZE, snapped))


class PathPlanner:
    """Stateless helper providing street-based path planning utilities."""

    @staticmethod
    def is_on_street(x, y):
        """Return True if the point lies on a street (grid line)."""
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def is_intersection(x, y):
        """Return True if the point is a street intersection."""
        return x % CELL_SIZE == 0 and y % CELL_SIZE == 0

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two (x, y) points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def next_position(x, y, tx, ty, budget):
        """Advance from (x, y) towards (tx, ty) along streets using a unit budget.

        The rule is: on a horizontal street move horizontally first; otherwise,
        on a vertical street move vertically; if off-road, snap to the nearest
        street first.  Movement never exceeds ``budget`` units.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            budget: Maximum number of units that may be travelled.

        Returns:
            A tuple ``(new_x, new_y, moved)`` where ``moved`` is the number of
            units actually travelled.
        """
        moved = 0
        while budget > 0 and (x, y) != (tx, ty):
            if y % CELL_SIZE == 0 and x != tx:
                step = min(budget, abs(tx - x))
                x += _sign(tx - x) * step
            elif x % CELL_SIZE == 0 and y != ty:
                step = min(budget, abs(ty - y))
                y += _sign(ty - y) * step
            elif y % CELL_SIZE != 0:
                line = snap_to_street(y)
                step = min(budget, abs(line - y))
                y += _sign(line - y) * step
            else:
                line = snap_to_street(x)
                step = min(budget, abs(line - x))
                x += _sign(line - x) * step
            if step == 0:
                break
            budget -= step
            moved += step
        return x, y, moved

    @staticmethod
    def plan_path(start, target):
        """Return the corner points of a right-angle street path.

        The returned list begins with ``start`` and ends with ``target``.  The
        turn direction matches :meth:`next_position`, so the drawn route is the
        same route a rider follows.

        Args:
            start: ``(x, y)`` starting point.
            target: ``(x, y)`` destination point.

        Returns:
            List of ``(x, y)`` tuples describing the path corners.
        """
        x, y = start
        tx, ty = target
        corners = []
        if y % CELL_SIZE == 0:
            corners.append((tx, y))
        elif x % CELL_SIZE == 0:
            corners.append((x, ty))
        else:
            line = snap_to_street(y)
            corners.append((x, line))
            corners.append((tx, line))
        corners.append((tx, ty))

        path = [(x, y)]
        for point in corners:
            if point != path[-1]:
                path.append(point)
        return path

    @staticmethod
    def plan_route(points):
        """Join several legs into one continuous route.

        Args:
            points: Ordered list of ``(x, y)`` waypoints.

        Returns:
            Flat list of ``(x, y)`` corner points for the whole route.
        """
        if not points:
            return []
        route = [points[0]]
        for start, end in zip(points, points[1:]):
            for point in PathPlanner.plan_path(start, end)[1:]:
                if point != route[-1]:
                    route.append(point)
        return route

    @staticmethod
    def path_length(points):
        """Return the total Manhattan length of a polyline of points."""
        return sum(
            PathPlanner.manhattan(a, b) for a, b in zip(points, points[1:])
        )

    @staticmethod
    def nearest_index(position, points):
        """Return the index of the point in ``points`` closest to ``position``.

        Args:
            position: ``(x, y)`` reference point.
            points: Non-empty list of ``(x, y)`` points.

        Returns:
            Index of the nearest point (by Manhattan distance).
        """
        best_index = 0
        best_distance = None
        for index, point in enumerate(points):
            distance = PathPlanner.manhattan(position, point)
            if best_distance is None or distance < best_distance:
                best_index = index
                best_distance = distance
        return best_index

    @staticmethod
    def ticks_for_distance(distance, speed):
        """Return the number of ticks needed to cover ``distance`` at ``speed``.

        Raises:
            ValueError: If ``speed`` is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        return int(math.ceil(distance / speed))
