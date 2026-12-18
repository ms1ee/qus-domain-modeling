"""Grid-based path planning for riders on the street network.

Streets are the lines whose x or y coordinate is a multiple of the cell size.
Restaurants and customers sit on street intersections (integer hundreds).
Riders are spawned at cell centres (non-hundred points) and first step onto
the nearest street, then always move along streets with right-angle turns.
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

    Movement rules:
        * A rider at a cell centre (off every street) first moves along x to
          the nearest vertical street.
        * A rider on a vertical street moves along y.
        * A rider on a horizontal street moves along x.
        * At an intersection the rider moves along x toward the target column
          first, then along y. Targets are always intersections, so the rider
          never leaves the street network. Riders do not block one another,
          so no deadlock can occur.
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
    def random_road_point(cls):
        """Return a random grid cell centre for a newly spawned rider.

        Cell centres (e.g. 50, 150, ...) are non-hundred points, so they are
        never restaurant/customer locations. From there the rider reaches the
        street network on its first movement.
        """
        cell = cls.cell_size()
        cells = PARAMS["grid_cells"]
        half = cell // 2
        return (random.randint(0, cells - 1) * cell + half,
                random.randint(0, cells - 1) * cell + half)

    @classmethod
    def _next_axis(cls, x, y, tx, ty):
        """Return the axis ("x" or "y") for a rider that is on a street."""
        cell = cls.cell_size()
        on_h = y % cell == 0
        on_v = x % cell == 0
        if on_h and not on_v:
            return "x"
        if on_v and not on_h:
            return "y"
        return "x" if x != tx else "y"

    @staticmethod
    def _axis_delta(value, target, cell, budget):
        """Return the signed move along one axis, at most ``budget`` long."""
        if value != target:
            dist = min(budget, abs(target - value))
            return dist if target > value else -dist
        offset = value % cell
        if offset == 0:
            return 0
        if offset * 2 >= cell:
            return min(budget, cell - offset)
        return -min(budget, offset)

    @staticmethod
    def _to_street_delta(value, cell, budget):
        """Return the signed move that reaches the nearest grid line."""
        offset = value % cell
        if offset * 2 >= cell:
            return min(budget, cell - offset)
        return -min(budget, offset)

    @classmethod
    def step_towards(cls, pos, target, max_dist):
        """Move from ``pos`` toward ``target`` along streets.

        Args:
            pos: Current (x, y) position.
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
            if x % cell != 0 and y % cell != 0:
                # Off-street (cell centre): reach the nearest vertical street.
                delta = cls._to_street_delta(x, cell, budget)
                x += delta
            elif cls._next_axis(x, y, tx, ty) == "x":
                delta = cls._axis_delta(x, tx, cell, budget)
                x += delta
            else:
                delta = cls._axis_delta(y, ty, cell, budget)
                y += delta
            if delta == 0:
                break
            used += abs(delta)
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
