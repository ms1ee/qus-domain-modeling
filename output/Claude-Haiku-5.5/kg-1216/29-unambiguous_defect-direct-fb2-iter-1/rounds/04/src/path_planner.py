"""Grid-based path planning on the street network.

Streets are the grid lines of the 800x800 map: every integer point whose x or
y coordinate is a multiple of 100 is a road point. Riders move only along road
points while travelling between cells. Restaurant and customer locations are
cell centres (off-street); they are reached through the top edge of their cell
(the access point) followed by a short straight approach.
"""

from collections import deque

import config

_DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))


class PathPlanner:
    """Plans unit-step routes between arbitrary map points.

    Routes are lists of integer points, one per unit of movement, excluding
    the start point and including the destination.
    """

    def __init__(self):
        """Create a planner bound to the configured map geometry."""
        self.map_size = config.MAP_SIZE
        self.cell_size = config.CELL_SIZE

    def is_on_map(self, x, y):
        """Return True if the point lies inside the 0-800 map bounds.

        Args:
            x (int): X coordinate.
            y (int): Y coordinate.
        """
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_road(self, x, y):
        """Return True if the point lies on a street (grid line) of the map.

        Args:
            x (int): X coordinate.
            y (int): Y coordinate.
        """
        return self.is_on_map(x, y) and (
            x % self.cell_size == 0 or y % self.cell_size == 0
        )

    def access_point(self, x, y):
        """Return the road point through which a location is reached.

        Road points are returned unchanged. For a cell centre, the top edge of
        the containing cell is returned, which is always on a horizontal street.

        Args:
            x (int): X coordinate of the location.
            y (int): Y coordinate of the location.

        Returns:
            tuple: ``(x, y)`` road point.
        """
        if self.is_road(x, y):
            return (x, y)
        cell_row = min(y, self.map_size - 1) // self.cell_size
        return (x, cell_row * self.cell_size)

    @staticmethod
    def straight_path(start, end):
        """Return unit steps from ``start`` to ``end``, moving x first then y.

        Args:
            start (tuple): Starting point (excluded from the result).
            end (tuple): Destination point (included in the result).

        Returns:
            list: Ordered list of ``(x, y)`` points.
        """
        points = []
        x, y = start
        while x != end[0]:
            x += 1 if end[0] > x else -1
            points.append((x, y))
        while y != end[1]:
            y += 1 if end[1] > y else -1
            points.append((x, y))
        return points

    def find_path(self, start, goal):
        """Find the shortest street-only path between two road points.

        Uses breadth-first search over road points so that the route follows
        streets and turns only at intersections.

        Args:
            start (tuple): Starting road point (excluded from the result).
            goal (tuple): Destination road point (included in the result).

        Returns:
            list | None: Path as a list of points, ``[]`` if start equals goal,
            or None if no street path exists.
        """
        start = tuple(start)
        goal = tuple(goal)
        if start == goal:
            return []
        if not (self.is_road(*start) and self.is_road(*goal)):
            return None

        parent = {start: None}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            if current == goal:
                break
            cx, cy = current
            for dx, dy in _DIRECTIONS:
                nxt = (cx + dx, cy + dy)
                if nxt in parent or not self.is_road(*nxt):
                    continue
                parent[nxt] = current
                queue.append(nxt)

        if goal not in parent:
            return None
        path = []
        node = goal
        while node != start:
            path.append(node)
            node = parent[node]
        path.reverse()
        return path

    def plan_route(self, start, target):
        """Plan a full unit-step route from any point to a target location.

        The route consists of an optional straight leg off the street (when the
        start is a cell centre), a street path between access points, and a
        straight approach into the target cell.

        Args:
            start (tuple): Current ``(x, y)`` position.
            target (tuple): Destination ``(x, y)`` location.

        Returns:
            list | None: Route points (start excluded, target included), or None
            if the route cannot be planned.
        """
        start = tuple(start)
        target = tuple(target)
        if not (self.is_on_map(*start) and self.is_on_map(*target)):
            return None

        route = []
        current = start
        if not self.is_road(*current):
            entry = self.access_point(*current)
            route.extend(self.straight_path(current, entry))
            current = entry

        exit_point = self.access_point(*target)
        street_leg = self.find_path(current, exit_point)
        if street_leg is None:
            return None
        route.extend(street_leg)
        route.extend(self.straight_path(exit_point, target))
        return route

    def route_length(self, start, target):
        """Return the number of unit steps of the planned route.

        Args:
            start (tuple): Current ``(x, y)`` position.
            target (tuple): Destination ``(x, y)`` location.

        Returns:
            int: Route length in units, or 0 if no route exists.
        """
        route = self.plan_route(start, target)
        return len(route) if route else 0
