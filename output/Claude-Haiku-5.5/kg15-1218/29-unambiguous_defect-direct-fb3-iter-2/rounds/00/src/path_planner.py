"""Grid-based path planning for riders moving along city streets."""

import logging

import grid

logger = logging.getLogger(__name__)


class PathPlanner:
    """Plans axis-aligned routes along the street lattice.

    Every street intersection lies at a multiple of 100 on both axes. Routes
    are straight lines or L-shapes (a single right-angle turn), so each leg
    follows a street. When an occupancy map is supplied, the planner selects
    the L-shape that passes fewer other riders, which reduces path conflicts.
    """

    @staticmethod
    def snap(point):
        """Return the street intersection nearest to ``point``.

        Args:
            point: Point ``(x, y)``.

        Returns:
            tuple[int, int]: Intersection point.
        """
        return grid.node_point(point[0], point[1])

    def plan(self, start, goal, occupied=None):
        """Plan a route from ``start`` to ``goal`` along streets.

        Args:
            start: Start point ``(x, y)``; snapped to the street lattice.
            goal: Goal point ``(x, y)``; snapped to the street lattice.
            occupied: Optional mapping ``node -> rider count`` used to avoid
                congested nodes.

        Returns:
            list[tuple[int, int]]: Corner waypoints ending at the goal node.
                Empty when start and goal are the same node.
        """
        s = self.snap(start)
        g = self.snap(goal)
        if s == g:
            return []
        routes = [self._l_route(s, g, True), self._l_route(s, g, False)]
        best = 0
        if occupied:
            best = min(range(len(routes)),
                       key=lambda i: (self._conflicts(s, routes[i], occupied), i))
        logger.debug("Planned route %s -> %s: %s", s, g, routes[best])
        return routes[best]

    @staticmethod
    def path_length(start, waypoints):
        """Return the total street length of a waypoint route.

        Args:
            start: Start point ``(x, y)``.
            waypoints: Corner waypoints in travel order.

        Returns:
            int: Total Manhattan length along the route.
        """
        total = 0
        current = start
        for point in waypoints:
            total += grid.manhattan(current, point)
            current = point
        return total

    @staticmethod
    def route_points(start, waypoints):
        """Return the polyline ``[start, *waypoints]`` for drawing.

        Args:
            start: Start point ``(x, y)``.
            waypoints: Corner waypoints in travel order.

        Returns:
            list[tuple[int, int]]: Polyline points.
        """
        return [start] + list(waypoints)

    @staticmethod
    def _l_route(start, goal, horizontal_first):
        """Build a straight or single-turn route between two nodes.

        Args:
            start: Snapped start node.
            goal: Snapped goal node.
            horizontal_first: Travel along x first when True.

        Returns:
            list[tuple[int, int]]: Waypoints ending at ``goal``.
        """
        if horizontal_first:
            corner = (goal[0], start[1])
        else:
            corner = (start[0], goal[1])
        waypoints = []
        if corner not in (start, goal):
            waypoints.append(corner)
        waypoints.append(goal)
        return waypoints

    @staticmethod
    def _walk(start, end):
        """Return the lattice nodes visited walking from start to end.

        The walk moves along x first, then along y. Start is excluded.

        Args:
            start: Start node.
            end: End node.

        Returns:
            list[tuple[int, int]]: Visited nodes including ``end``.
        """
        nodes = []
        x, y = start
        step_x = grid.CELL_SIZE if end[0] > x else -grid.CELL_SIZE
        while x != end[0]:
            x += step_x
            nodes.append((x, y))
        step_y = grid.CELL_SIZE if end[1] > y else -grid.CELL_SIZE
        while y != end[1]:
            y += step_y
            nodes.append((x, y))
        return nodes

    def _conflicts(self, start, waypoints, occupied):
        """Count other riders located on the nodes of a route.

        Args:
            start: Snapped start node.
            waypoints: Route waypoints.
            occupied: Mapping ``node -> rider count``.

        Returns:
            int: Total number of rider occupancies along the route.
        """
        total = 0
        current = start
        for point in waypoints:
            for node in self._walk(current, point):
                total += occupied.get(node, 0)
            current = point
        return total
