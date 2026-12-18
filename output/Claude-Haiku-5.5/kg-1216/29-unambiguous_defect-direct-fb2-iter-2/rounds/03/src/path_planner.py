"""Grid-based path planning for the 800x800 dispatch map.

Movement rules:
    * Riders move one axis at a time, in whole units per tick.
    * When on a horizontal street (y on a grid line) they travel along it
      first; when on a vertical street they travel along it first.
    * When directly above or below (same x) or beside (same y) the target,
      the rider moves straight towards it (special case).
    * Off-street positions fall back to horizontal-then-vertical movement.

Deadlock/conflict handling: riders are not physically blocked by each
other in this simulator, so no path conflict can deadlock a rider.
"""

import math
import random

import config


def cell_center(value):
    """Snap a coordinate to the centre of its grid cell.

    Implements center = (value // 100) * 100 + 50. Values equal to the map
    edge (800) are clamped into the last cell.

    Args:
        value: Integer coordinate in the range 0-800.

    Returns:
        The cell centre coordinate.

    Raises:
        ValueError: If value is outside the map bounds.
    """
    number = int(value)
    if number < 0 or number > config.MAP_SIZE:
        raise ValueError(
            f"coordinate {value} is outside 0-{config.MAP_SIZE}"
        )
    index = min(number // config.CELL_SIZE, config.GRID_DIM - 1)
    return index * config.CELL_SIZE + config.HALF_CELL


def snap_to_grid_center(x, y):
    """Convert raw map coordinates into grid cell centre coordinates.

    Args:
        x: Raw x coordinate (0-800).
        y: Raw y coordinate (0-800).

    Returns:
        Tuple (center_x, center_y).
    """
    return cell_center(x), cell_center(y)


def is_on_street(x, y):
    """Return True if the point lies on a grid line (a street)."""
    return x % config.CELL_SIZE == 0 or y % config.CELL_SIZE == 0


def manhattan(a, b):
    """Return the Manhattan distance between two (x, y) points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def random_road_point():
    """Pick a random integer point located on a street.

    Returns:
        Tuple (x, y) on a horizontal or vertical grid line.
    """
    line = random.randint(0, config.GRID_DIM) * config.CELL_SIZE
    along = random.randint(0, config.MAP_SIZE)
    if random.random() < 0.5:
        return along, line
    return line, along


class PathPlanner:
    """Computes street-preferring movement for riders on the grid."""

    @staticmethod
    def choose_axis(x, y, tx, ty):
        """Decide which axis to move along next.

        Args:
            x, y: Current position.
            tx, ty: Target position (must differ from the current position).

        Returns:
            "x" or "y".
        """
        if x == tx:
            return "y"  # special case: directly above or below target
        if y == ty:
            return "x"  # special case: directly beside target
        if y % config.CELL_SIZE == 0:
            return "x"  # on a horizontal street: keep travelling along it
        if x % config.CELL_SIZE == 0:
            return "y"  # on a vertical street: keep travelling along it
        return "x"

    def step(self, x, y, tx, ty, speed):
        """Advance a position towards a target by up to `speed` units.

        Args:
            x, y: Current position.
            tx, ty: Target position.
            speed: Maximum units of movement this tick.

        Returns:
            Tuple (new_x, new_y, distance_moved).
        """
        remaining = max(0, int(speed))
        moved = 0
        while remaining > 0 and (x, y) != (tx, ty):
            if self.choose_axis(x, y, tx, ty) == "x":
                delta = tx - x
                amount = min(abs(delta), remaining)
                x += amount if delta > 0 else -amount
            else:
                delta = ty - y
                amount = min(abs(delta), remaining)
                y += amount if delta > 0 else -amount
            remaining -= amount
            moved += amount
        return x, y, moved

    def route_points(self, start, targets):
        """Compute every unit-step point along a multi-destination route.

        Args:
            start: Starting (x, y).
            targets: Ordered list of (x, y) destinations.

        Returns:
            List of (x, y) points visited, excluding the start point.
        """
        points = []
        x, y = start
        for tx, ty in targets:
            while (x, y) != (tx, ty):
                x, y, _ = self.step(x, y, tx, ty, 1)
                points.append((x, y))
        return points

    @staticmethod
    def estimate_ticks(start, targets, speed):
        """Estimate the number of ticks needed to visit all targets in order.

        Args:
            start: Starting (x, y).
            targets: Ordered list of (x, y) destinations.
            speed: Movement speed in units per tick (must be positive).

        Returns:
            Estimated integer tick count.
        """
        speed = max(1, int(speed))
        total = 0
        current = start
        for target in targets:
            total += math.ceil(manhattan(current, target) / speed)
            current = target
        return total
