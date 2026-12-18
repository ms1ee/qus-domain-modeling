"""Grid-based path planning and step-wise movement along streets.

Riders prefer to travel along streets: a horizontal move keeps the y
coordinate on a grid line, and a vertical move keeps the x coordinate on a
grid line. Right-angle turns happen at intersections.
"""

import logging

from grid import GridMap, Location, Route, manhattan

logger = logging.getLogger("dispatch.path")


class PathPlanner:
    """Plans routes and computes one tick of movement along streets."""

    def __init__(self, grid_map=None):
        """Create a planner bound to a grid map.

        Args:
            grid_map: Optional ``GridMap``; a default 800x800 map is used
                when omitted.
        """
        self.grid_map = grid_map or GridMap()

    def next_position(self, x, y, target_x, target_y, budget):
        """Advance a point toward a target by at most ``budget`` units.

        Movement priority: horizontal along the current street first (when
        the point lies on a horizontal street), otherwise vertical along the
        current street. If the point is not on any street, it falls back to
        moving horizontally and then vertically so it always progresses.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            target_x: Target x coordinate.
            target_y: Target y coordinate.
            budget: Maximum distance (units) that can be travelled this tick.

        Returns:
            A tuple ``(new_x, new_y, special_case)`` where ``special_case`` is
            True when the point is directly above or below the target.
        """
        cell = self.grid_map.cell_size
        remaining = int(budget)
        while remaining > 0 and (x, y) != (target_x, target_y):
            if y % cell == 0 and x != target_x:
                step = min(remaining, abs(target_x - x))
                x += step if target_x > x else -step
                remaining -= step
            elif x % cell == 0 and y != target_y:
                step = min(remaining, abs(target_y - y))
                y += step if target_y > y else -step
                remaining -= step
            elif x != target_x:
                logger.warning("Point (%s, %s) is off the street network.",
                               x, y)
                step = min(remaining, abs(target_x - x))
                x += step if target_x > x else -step
                remaining -= step
            else:
                step = min(remaining, abs(target_y - y))
                y += step if target_y > y else -step
                remaining -= step
        special_case = x == target_x and y != target_y
        return x, y, special_case

    def corner_between(self, start, end):
        """Return the turning point used to join two street-aligned points.

        If ``start`` lies on a horizontal street the route moves horizontally
        first; otherwise it moves vertically first.

        Args:
            start: ``(x, y)`` tuple of the departure point.
            end: ``(x, y)`` tuple of the destination point.

        Returns:
            A ``(x, y)`` tuple of the corner point.
        """
        cell = self.grid_map.cell_size
        if start[1] % cell == 0:
            return (end[0], start[1])
        return (start[0], end[1])

    def plan_route(self, start, restaurant, customer):
        """Plan the continuous route start -> restaurant -> customer.

        Multi-destination optimisation: the pickup is always visited before
        the delivery, and corners are chosen so the path follows streets.

        Args:
            start: ``(x, y)`` rider position.
            restaurant: ``(x, y)`` restaurant location.
            customer: ``(x, y)`` customer location.

        Returns:
            A ``Route`` whose waypoints start at ``start``.
        """
        waypoints = [Location(int(start[0]), int(start[1]))]
        total = 0
        current = (start[0], start[1])
        for destination in (restaurant, customer):
            corner = self.corner_between(current, destination)
            for point in (corner, destination):
                if point == current:
                    continue
                total += manhattan(current, point)
                current = point
                waypoints.append(Location(int(point[0]), int(point[1])))
        return Route(waypoints=waypoints, total_distance=total)
