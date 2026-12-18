"""Grid-based path planning for the 8x8 food delivery map.

Streets run along the grid lines (coordinates that are multiples of the
cell size). Cell centres (e.g. 50, 150, ...) lie inside cells. Routes are
composed of axis-aligned legs; when two L-shaped alternatives exist, the
one whose legs run along streets is preferred. Riders that are already
standing on a planned corner receive a conflict penalty so that routes
avoid stacking on the same point.
"""

import config


def clamp(value, low, high):
    """Clamp ``value`` into the closed interval ``[low, high]``.

    Args:
        value: Number to clamp.
        low: Lower bound.
        high: Upper bound.

    Returns:
        The clamped value.
    """
    return max(low, min(high, value))


def to_grid_center(x, y):
    """Convert a raw map coordinate into the centre of its grid cell.

    Uses ``center = (grid // CELL_SIZE) * CELL_SIZE + CELL_CENTER_OFFSET``.
    Coordinates outside the map are clamped to the nearest edge cell.

    Args:
        x: Raw x coordinate (0-800).
        y: Raw y coordinate (0-800).

    Returns:
        A tuple ``(center_x, center_y)``.
    """
    col = clamp(int(x) // config.CELL_SIZE, 0, config.GRID_SIZE - 1)
    row = clamp(int(y) // config.CELL_SIZE, 0, config.GRID_SIZE - 1)
    return (col * config.CELL_SIZE + config.CELL_CENTER_OFFSET,
            row * config.CELL_SIZE + config.CELL_CENTER_OFFSET)


def manhattan(a, b):
    """Return the Manhattan distance between two points.

    Args:
        a: Point ``(x, y)``.
        b: Point ``(x, y)``.

    Returns:
        Integer distance ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def is_street_segment(a, b):
    """Return True when an axis-aligned segment lies on a street.

    A horizontal segment is on a street when its y coordinate is a grid
    line; a vertical segment is on a street when its x coordinate is a
    grid line.

    Args:
        a: Segment start point.
        b: Segment end point.

    Returns:
        True if the segment runs along a street, otherwise False.
    """
    if a[1] == b[1]:
        return a[1] % config.CELL_SIZE == 0
    if a[0] == b[0]:
        return a[0] % config.CELL_SIZE == 0
    return False


class PathPlanner:
    """Plans routes and performs single-tick movement on the grid.

    Attributes:
        occupied: Set of points currently occupied by other riders. Corners
            in this set are penalised to reduce path conflicts.
    """

    STREET_BONUS = 1
    CONFLICT_PENALTY = 2

    def __init__(self, occupied=None):
        """Create a planner.

        Args:
            occupied: Optional iterable of points occupied by other riders.
        """
        self.occupied = set(occupied) if occupied else set()

    def plan(self, start, goal):
        """Compute the waypoints from ``start`` to ``goal``.

        Special cases:
            * Start equals goal: an empty list is returned.
            * Goal directly above/below/beside the start: a straight single
              leg is returned.
            * Otherwise an L-shaped route is chosen with the best street
              score (ties prefer horizontal-first).

        Args:
            start: Current position ``(x, y)``.
            goal: Target position ``(x, y)``.

        Returns:
            A list of waypoints after ``start``; the last element is ``goal``.
            Empty when already at the goal.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        if start[0] == goal[0] or start[1] == goal[1]:
            return [goal]
        corner_h = (goal[0], start[1])
        corner_v = (start[0], goal[1])
        if self._score(start, corner_h, goal) >= self._score(start, corner_v, goal):
            corner = corner_h
        else:
            corner = corner_v
        return [corner, goal]

    def _score(self, start, corner, goal):
        """Score an L-shaped candidate corner (higher is better).

        Args:
            start: Route start point.
            corner: Candidate corner point.
            goal: Route end point.

        Returns:
            Integer score.
        """
        score = 0
        if is_street_segment(start, corner):
            score += self.STREET_BONUS
        if is_street_segment(corner, goal):
            score += self.STREET_BONUS
        if corner in self.occupied:
            score -= self.CONFLICT_PENALTY
        return score

    @staticmethod
    def step_towards(position, target, budget):
        """Move from ``position`` toward ``target`` by at most ``budget`` units.

        Movement is axis-aligned: x is adjusted first, then y.

        Args:
            position: Current point ``(x, y)``.
            target: Point to move toward.
            budget: Maximum number of units to travel this call.

        Returns:
            A tuple ``((new_x, new_y), remaining_budget)``.
        """
        x, y = position
        tx, ty = target
        dx = tx - x
        dy = ty - y
        if dx != 0 and budget > 0:
            step = min(budget, abs(dx))
            x += step if dx > 0 else -step
            budget -= step
        if dy != 0 and budget > 0:
            step = min(budget, abs(dy))
            y += step if dy > 0 else -step
            budget -= step
        return (x, y), budget

    @staticmethod
    def route_length(start, waypoints):
        """Return the total travelled Manhattan length along waypoints.

        Args:
            start: Starting point.
            waypoints: Ordered list of points.

        Returns:
            Integer total length.
        """
        total = 0
        current = start
        for point in waypoints:
            total += manhattan(current, point)
            current = point
        return total
