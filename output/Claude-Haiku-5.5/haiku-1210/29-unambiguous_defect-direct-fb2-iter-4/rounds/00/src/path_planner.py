"""Grid-based path planning for riders on the street network.

The street network consists of the lines whose x or y coordinate is a
multiple of the cell size. Restaurants and customers sit on street
intersections. Riders always move along streets, using horizontal and
vertical straight-line moves with right-angle turns at intersections.
"""

import logging
import random

from config import PARAMS

logger = logging.getLogger("dispatch.path")


def manhattan(a, b):
    """Return the Manhattan (street) distance between two points.

    Args:
        a: (x, y) tuple.
        b: (x, y) tuple.

    Returns:
        Integer distance in coordinate units.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class PathPlanner:
    """Pathfinding helpers for the 8x8 street grid.

    Movement rule: while a rider is on a horizontal street (y on a grid
    line) it moves along x toward the target; otherwise it is on a vertical
    street and moves along y. Because targets are always intersections,
    this rule keeps the rider on the street network at every step, and
    since riders never block each other, no deadlock can occur.
    """

    @staticmethod
    def cell_size():
        """Return the grid cell size in coordinate units."""
        return PARAMS["cell_size"]

    @staticmethod
    def map_size():
        """Return the maximum coordinate value."""
        return PARAMS["map_size"]

    @classmethod
    def snap_coordinate(cls, value):
        """Convert a raw coordinate to the nearest street intersection.

        Args:
            value: Integer coordinate in the range 0..map_size.

        Returns:
            The nearest multiple of the cell size (grid node coordinate).

        Raises:
            ValueError: If the value is outside the map range.
        """
        size = cls.map_size()
        cell = cls.cell_size()
        value = int(value)
        if value < 0 or value > size:
            raise ValueError(f"coordinate {value} is outside 0-{size}")
        snapped = ((value + cell // 2) // cell) * cell
        return min(snapped, size)

    @classmethod
    def is_on_road(cls, x, y):
        """Return True if the point lies on a street.

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        cell = cls.cell_size()
        return x % cell == 0 or y % cell == 0

    @classmethod
    def random_intersection(cls):
        """Return a random street intersection (used for rider spawning)."""
        cell = cls.cell_size()
        nodes = cls.map_size() // cell
        return (random.randint(0, nodes) * cell,
                random.randint(0, nodes) * cell)

    @classmethod
    def step_towards(cls, pos, target, max_dist):
        """Move from ``pos`` toward ``target`` along streets.

        Args:
            pos: Current (x, y) position on a street.
            target: Destination (x, y) intersection.
            max_dist: Maximum distance to travel this call.

        Returns:
            Tuple ``((new_x, new_y), distance_used)``.
        """
        cell = cls.cell_size()
        x, y = pos
        tx, ty = target
        used = 0
        while used < max_dist and (x, y) != (tx, ty):
            budget = max_dist - used
            if y % cell == 0 and x != tx:
                step = min(budget, abs(tx - x))
                x += step if tx > x else -step
            else:
                if y == ty:
                    break
                step = min(budget, abs(ty - y))
                y += step if ty > y else -step
            if step <= 0:
                break
            used += step
        return (x, y), used

    @classmethod
    def route_points(cls, start, stops):
        """Compute every lattice point of the route through ``stops``.

        Args:
            start: Starting (x, y) position.
            stops: Ordered list of (x, y) destinations.

        Returns:
            List of (x, y) points including the start point.
        """
        cur = tuple(start)
        points = [cur]
        for stop in stops:
            stop = tuple(stop)
            while cur != stop:
                cur, used = cls.step_towards(cur, stop, 1)
                if used == 0:
                    break
                points.append(cur)
        return points
